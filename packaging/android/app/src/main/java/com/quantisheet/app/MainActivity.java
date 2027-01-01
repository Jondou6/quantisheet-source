package com.quantisheet.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.graphics.Color;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.CancellationSignal;
import android.os.ParcelFileDescriptor;
import android.print.PageRange;
import android.print.PrintAttributes;
import android.print.PrintDocumentAdapter;
import android.print.PrintDocumentInfo;
import android.print.PrintManager;
import android.graphics.pdf.PdfRenderer;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.text.Html;
import android.text.method.LinkMovementMethod;
import android.util.Base64;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.MimeTypeMap;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;

/**
 * QuantiSheet for Android: one screen, the system web view showing the
 * bundled QuantiSheet web build (PDF.js + Pyodide), on phones and tablets.
 * The same bridge script as the iPhone and iPad app carries messages
 * between the page and this class:
 *
 *   page to app:  ready | opened | openError | foreignDoc | pickPDF | about |
 *                 exportBegin / exportChunk / exportEnd | log
 *   app to page:  QSNativeBridge.openBegin(name), openChunk(base64), openEnd()
 *
 * Open: a PDF from another app ("Open with", Share), or the system file
 * picker. Save PDF writes over the original when Android lets it, and
 * otherwise offers Save to device or Share. Nothing uses the network.
 */
public final class MainActivity extends Activity {
    static final String TAG = "QuantiSheet";
    static final String SOURCE_REPO = "https://github.com/Jondou6/quantisheet-source";

    private static final int REQ_PICK_PDF = 1;
    private static final int REQ_FILE_CHOOSER = 2;
    private static final int REQ_SAVE_AS = 3;

    /** raw bytes per openChunk call (a multiple of 3, so base64 has no padding inside) */
    private static final int CHUNK = 1536 * 1024;
    private static final long MAX_OPEN_BYTES = 1500L * 1024 * 1024;
    private static final int PAGE_COLOR = Color.rgb(246, 248, 247);

    /** The PDF Android handed over most recently (null once the web app opens another by itself). */
    private static final class Opened {
        final String name;
        final Uri uri;
        final boolean writable;

        Opened(String name, Uri uri, boolean writable) {
            this.name = name;
            this.uri = uri;
            this.writable = writable;
        }
    }

    /** Where a PDF's bytes come from. */
    private interface Source {
        InputStream open() throws IOException;
    }

    /** A file the web app is saving, arriving in pieces. */
    private static final class Export {
        final File file;
        final OutputStream out;
        /** Print Preview's print-ready PDF: for Android's print screen. */
        final boolean print;

        Export(File file, OutputStream out, boolean print) {
            this.file = file;
            this.out = out;
            this.print = print;
        }
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Object readyLock = new Object();
    private final Map<String, Export> exports = new ConcurrentHashMap<>();

    private WebAssets assets;
    private FrameLayout root;
    private WebView web;
    private boolean pageReady;
    private volatile Opened current;
    private ValueCallback<Uri[]> fileChooser;
    private File saveAsSource;
    private boolean debuggable;

    // ---- start ---------------------------------------------------------

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        debuggable = (getApplicationInfo().flags & ApplicationInfo.FLAG_DEBUGGABLE) != 0;
        assets = new WebAssets(getAssets());

        root = new FrameLayout(this);
        root.setBackgroundColor(PAGE_COLOR);
        setContentView(root, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        keepClearOfSystemBars();

        if (Build.VERSION.SDK_INT >= 33) {
            // Back puts QuantiSheet in the background with the plan still
            // open; it does not close the app and lose unsaved work.
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                    () -> moveTaskToBack(true));
        }

        io.execute(() -> deleteTree(ExportProvider.root(this), false));
        buildWebView();
        if (savedInstanceState == null) handleIntent(getIntent());
    }

    /**
     * Android 15 and later draw every app behind the status bar and the
     * navigation bar. The web view is kept inside them (and above the
     * keyboard), so no button of the web app sits under a system bar or
     * the camera cut-out.
     */
    private void keepClearOfSystemBars() {
        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
        }
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            if (Build.VERSION.SDK_INT >= 30) {
                Insets in = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(in.left, in.top, in.right, in.bottom);
                return WindowInsets.CONSUMED;
            }
            return view.onApplyWindowInsets(insets);
        });
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void buildWebView() {
        setPageReady(false);
        WebView.setWebContentsDebuggingEnabled(debuggable);
        web = new WebView(this);
        web.setBackgroundColor(PAGE_COLOR);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);          // only the bundled web build ever loads
        s.setDomStorageEnabled(true);          // the web app's settings
        s.setDatabaseEnabled(true);            // Recent jobs (IndexedDB)
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        s.setSupportMultipleWindows(false);    // target=_blank comes to shouldOverrideUrlLoading
        s.setSupportZoom(false);               // the page zooms the plan itself
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setSafeBrowsingEnabled(false);       // nothing is browsed; no look-ups
        web.addJavascriptInterface(new Bridge(), "QSAndroid");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());
        root.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        if (assets.bundleAvailable()) {
            web.loadUrl(WebAssets.START_URL);
            checkWebViewVersion();
        } else {
            alert("This copy of QuantiSheet was built without its web files, so it can't start.");
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleIntent(intent);
    }

    /**
     * Android 12 and earlier only. Android 13 and later use the callback
     * registered in onCreate (this method is no longer called there).
     */
    @Override
    @SuppressWarnings("deprecation")
    @SuppressLint("GestureBackNavigation")
    public void onBackPressed() {
        moveTaskToBack(true);
    }

    @Override
    protected void onDestroy() {
        io.shutdownNow();
        setPageReady(true);                    // let a waiting reader finish
        if (web != null) {
            root.removeView(web);
            web.destroy();
            web = null;
        }
        super.onDestroy();
    }

    /**
     * The bundled PDF viewer (PDF.js 4.10) needs a web view based on
     * Chromium 119 or later. Android updates the web view through the app
     * store, apart from the system; on a device where it never was updated
     * the page stays blank, so say what to do instead.
     */
    private static final int MIN_WEBVIEW = 119;

    private void checkWebViewVersion() {
        String name = "";
        String pkg = "";
        try {
            PackageInfo info = WebView.getCurrentWebViewPackage();
            if (info != null) {
                name = info.versionName == null ? "" : info.versionName;
                pkg = info.packageName == null ? "" : info.packageName;
            }
        } catch (RuntimeException e) {
            Log.w(TAG, "QS webview version unknown: " + e);
        }
        int major = webViewMajor(name);
        Log.i(TAG, "QS webview " + pkg + " " + name);
        final String shown = name.isEmpty() ? "unknown" : name;
        if (major > 0 && major < MIN_WEBVIEW) {
            webViewTooOld(shown);
            return;
        }
        // Version not readable, or something else kept the page from starting.
        main.postDelayed(() -> {
            boolean ready;
            synchronized (readyLock) { ready = pageReady; }
            if (!ready && !isFinishing()) {
                Log.w(TAG, "QS not ready after 30 s, webview " + shown);
                if (major <= 0) webViewTooOld(shown);
            }
        }, 30000);
    }

    /** "119.0.6045.66" gives 119; 0 when it can't be read. */
    static int webViewMajor(String versionName) {
        if (versionName == null) return 0;
        int n = 0, i = 0;
        while (i < versionName.length() && Character.isDigit(versionName.charAt(i)) && n < 100000) {
            n = n * 10 + (versionName.charAt(i) - '0');
            i++;
        }
        return n;
    }

    private void webViewTooOld(String version) {
        Log.w(TAG, "QS webview too old: " + version);
        alert("QuantiSheet needs a newer \"Android System WebView\" than this device has "
                + "(version " + version + "; it needs " + MIN_WEBVIEW + " or later).\n\n"
                + "Update \"Android System WebView\" (on some devices, \"Chrome\") in your "
                + "app store, then open QuantiSheet again.");
    }

    private void setPageReady(boolean ready) {
        synchronized (readyLock) {
            pageReady = ready;
            readyLock.notifyAll();
        }
    }

    // ---- PDFs coming in ----------------------------------------------------

    @SuppressWarnings("deprecation")
    private void handleIntent(Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_VIEW.equals(action) && intent.getData() != null) {
            Uri uri = intent.getData();
            boolean canWrite = "content".equals(uri.getScheme())
                    && ((intent.getFlags() & Intent.FLAG_GRANT_WRITE_URI_PERMISSION) != 0
                    || checkCallingOrSelfUriPermission(uri, Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
                    == PackageManager.PERMISSION_GRANTED);
            receive(uri, canWrite);
        } else if (Intent.ACTION_SEND.equals(action)) {
            Object stream = intent.getParcelableExtra(Intent.EXTRA_STREAM);
            // a shared PDF is a copy: the original can't be written over
            if (stream instanceof Uri) receive((Uri) stream, false);
        } else if (debuggable && intent.hasExtra("qsOpenSample")) {
            // debug builds only (the emulator check): the made-up plan from
            // the debug assets, handed over as a copy
            String name = "Sample Plan A101.pdf";
            io.execute(() -> feed(name, () -> getAssets().open(name),
                    new Opened(name, Uri.EMPTY, false)));
        } else if (debuggable && intent.hasExtra("qsTapSavePdf")) {
            // debug builds only (the emulator check): press the page's Save PDF
            if (web != null) {
                web.evaluateJavascript("(function(){var b=document.querySelector('#qsWebSavePdf')||"
                        + "Array.from(document.querySelectorAll('button')).find(function(x){"
                        + "return /^Save PDF/.test(x.textContent.trim())});if(b)b.click();})()", null);
            }
        }
    }

    /** Read a PDF Android handed over and pass it to the page. */
    private void receive(Uri uri, boolean writable) {
        io.execute(() -> {
            String name = displayName(uri);
            if (pointsIntoThisApp(uri)) {
                alert("QuantiSheet can't open " + name + ".");
                return;
            }
            long size = sizeOf(uri);
            if (size > MAX_OPEN_BYTES) {
                alert(name + " is too large to open on this device.");
                return;
            }
            feed(name, () -> {
                InputStream in = getContentResolver().openInputStream(uri);
                if (in == null) throw new IOException("The file could not be read.");
                return in;
            }, new Opened(name, uri, writable));
        });
    }

    /** A file: address inside this app's own storage is never a PDF someone sent. */
    private boolean pointsIntoThisApp(Uri uri) {
        if (!"file".equals(uri.getScheme()) || uri.getPath() == null) return false;
        try {
            String path = new File(uri.getPath()).getCanonicalPath();
            String own = getDataDir().getCanonicalPath();
            return path.equals(own) || path.startsWith(own + File.separator);
        } catch (IOException e) {
            return true;
        }
    }

    /** Runs on the io thread: send the bytes to the page in base64 pieces. */
    private void feed(String name, Source source, Opened opened) {
        try (InputStream in = source.open()) {
            byte[] buf = new byte[CHUNK];
            int n = readFully(in, buf);
            if (!looksLikePdf(buf, n)) {
                alert(name + " isn't a PDF, so QuantiSheet can't open it.");
                return;
            }
            synchronized (readyLock) {
                while (!pageReady) readyLock.wait();
            }
            // from here Save PDF means this file
            current = opened;
            js("window.QSNativeBridge.openBegin(" + JSONObject.quote(name) + ")");
            long total = 0;
            while (n > 0) {
                total += n;
                if (total > MAX_OPEN_BYTES) {
                    js("window.QSNativeBridge.openBegin('')");   // drops the pieces sent so far
                    current = null;
                    alert(name + " is too large to open on this device.");
                    return;
                }
                js("window.QSNativeBridge.openChunk('"
                        + Base64.encodeToString(buf, 0, n, Base64.NO_WRAP) + "')");
                n = readFully(in, buf);
            }
            js("window.QSNativeBridge.openEnd()");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception e) {
            alert("QuantiSheet couldn't read " + name + "."
                    + (e.getMessage() != null ? "\n" + e.getMessage() : ""));
        }
    }

    /** Run a script in the page and wait until the page has taken it. */
    private void js(String code) throws InterruptedException {
        CountDownLatch done = new CountDownLatch(1);
        main.post(() -> {
            if (web == null) {
                done.countDown();
                return;
            }
            web.evaluateJavascript(code, value -> done.countDown());
        });
        done.await(120, TimeUnit.SECONDS);
    }

    private String displayName(Uri uri) {
        String name = null;
        if ("content".equals(uri.getScheme())) {
            try (Cursor c = getContentResolver().query(uri,
                    new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                if (c != null && c.moveToFirst() && !c.isNull(0)) name = c.getString(0);
            } catch (Exception ignored) {
                // some apps' providers don't answer; the address's last part will do
            }
        }
        if (name == null || name.trim().isEmpty()) name = uri.getLastPathSegment();
        if (name == null || name.trim().isEmpty()) name = "document.pdf";
        name = safeFileName(name);
        return name;
    }

    private long sizeOf(Uri uri) {
        if (!"content".equals(uri.getScheme())) return -1;
        try (Cursor c = getContentResolver().query(uri,
                new String[] {OpenableColumns.SIZE}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) return c.getLong(0);
        } catch (Exception ignored) {
            // unknown size: the reader stops at the limit instead
        }
        return -1;
    }

    static int readFully(InputStream in, byte[] buf) throws IOException {
        int off = 0;
        while (off < buf.length) {
            int n = in.read(buf, off, buf.length - off);
            if (n < 0) break;
            off += n;
        }
        return off;
    }

    /** The %PDF- header may have a few junk bytes in front of it. */
    static boolean looksLikePdf(byte[] buf, int len) {
        byte[] sig = {'%', 'P', 'D', 'F', '-'};
        int end = Math.min(len, 1024) - sig.length;
        for (int i = 0; i <= end; i++) {
            int j = 0;
            while (j < sig.length && buf[i + j] == sig[j]) j++;
            if (j == sig.length) return true;
        }
        return false;
    }

    static boolean looksLikePdf(File file) {
        byte[] buf = new byte[1024];
        try (InputStream in = new FileInputStream(file)) {
            return looksLikePdf(buf, readFully(in, buf));
        } catch (IOException e) {
            return false;
        }
    }

    static String safeFileName(String raw) {
        String name = raw == null ? "" : raw.replace('/', '-').replace('\\', '-')
                .replace(':', '-').replaceAll("[\\x00-\\x1f]", "").trim();
        if (name.isEmpty() || name.equals(".") || name.equals("..")) name = "QuantiSheet";
        return name;
    }

    // ---- messages from the page --------------------------------------------

    private final class Bridge {
        /** Called by android-shim.js on the web view's own bridge thread. */
        @JavascriptInterface
        public void postMessage(String json) {
            try {
                handle(new JSONObject(json));
            } catch (Exception e) {
                Log.w(TAG, "bridge message not handled: " + e);
            }
        }
    }

    private void handle(JSONObject msg) throws IOException {
        String type = msg.optString("type");
        switch (type) {
            case "ready":
                Log.i(TAG, "QS ready qsWeb=" + msg.optBoolean("qsWeb")
                        + " hasOpen=" + msg.optBoolean("hasOpen") + " " + msg.optString("href"));
                setPageReady(true);
                break;
            case "opened":
                Log.i(TAG, "QS opened " + msg.optString("name") + " " + msg.optLong("size"));
                break;
            case "foreignDoc":
                // the web app opened a PDF by itself (Recent jobs): Save PDF
                // no longer means the file Android handed over
                current = null;
                break;
            case "openError":
                Log.i(TAG, "QS openError " + msg.optString("message"));
                current = null;
                alert(msg.optString("name", "The PDF") + " couldn't be opened. "
                        + msg.optString("message"));
                break;
            case "pickPDF":
                main.post(this::pickPdf);
                break;
            case "about":
                main.post(this::showAbout);
                break;
            case "exportBegin": {
                File dir = new File(ExportProvider.root(this), UUID.randomUUID().toString());
                if (!dir.mkdirs()) throw new IOException("no room for " + dir);
                File file = new File(dir, safeFileName(msg.optString("name", "QuantiSheet")));
                exports.put(msg.optString("id"), new Export(file, new FileOutputStream(file),
                        msg.optBoolean("print", false)));
                break;
            }
            case "exportChunk": {
                Export e = exports.get(msg.optString("id"));
                if (e != null) e.out.write(Base64.decode(msg.optString("data"), Base64.DEFAULT));
                break;
            }
            case "exportEnd": {
                Export e = exports.remove(msg.optString("id"));
                if (e != null) {
                    e.out.close();
                    Log.i(TAG, "QS export " + e.file.getName() + " " + e.file.length()
                            + (e.print ? " (print)" : ""));
                    if (e.print && looksLikePdf(e.file)) main.post(() -> printPdf(e.file));
                    else main.post(() -> exportFinished(e.file));
                }
                break;
            }
            case "log":
                if (debuggable) Log.d(TAG, "[web] " + msg.optString("message"));
                break;
            default:
                break;
        }
    }

    // ---- printing ----------------------------------------------------------------

    /**
     * Print (Jan 1, 2027): the web app's Print Preview makes one print-ready
     * PDF (the drawing kept as lines, at the size and scale chosen there) and
     * hands it over marked for printing. It goes to Android's own print
     * screen (PrintManager): any printer with a print service, or Save as
     * PDF. The web view itself has no window.print. Without a print service
     * the file is offered to save or share instead.
     */
    private void printPdf(File file) {
        if (isFinishing()) return;
        PrintManager pm = (PrintManager) getSystemService(Context.PRINT_SERVICE);
        String job = file.getName().replaceAll("(?i)\\.pdf$", "");
        if (pm == null) {
            offerFile("Print", "This device has no printing. Save the PDF or share it to a printer's app.", file);
            return;
        }
        try {
            pm.print(job, new PdfFileAdapter(file, job), new PrintAttributes.Builder().build());
        } catch (RuntimeException e) {
            Log.w(TAG, "print: " + e);
            offerFile("Print", "The print screen didn't open (" + e.getMessage()
                    + "). Save the PDF or share it to a printer's app.", file);
        }
    }

    /** Hands a finished PDF file to the print framework as it is. */
    static final class PdfFileAdapter extends PrintDocumentAdapter {
        private final File file;
        private final String name;

        PdfFileAdapter(File file, String name) {
            this.file = file;
            this.name = name;
        }

        static int pageCount(File file) {
            try (ParcelFileDescriptor fd = ParcelFileDescriptor.open(file, ParcelFileDescriptor.MODE_READ_ONLY);
                 PdfRenderer r = new PdfRenderer(fd)) {
                return r.getPageCount();
            } catch (Exception | LinkageError e) {
                return PrintDocumentInfo.PAGE_COUNT_UNKNOWN;
            }
        }

        @Override
        public void onLayout(PrintAttributes oldAttributes, PrintAttributes newAttributes,
                             CancellationSignal cancel, LayoutResultCallback callback, Bundle extras) {
            if (cancel.isCanceled()) {
                callback.onLayoutCancelled();
                return;
            }
            PrintDocumentInfo info = new PrintDocumentInfo.Builder(name + ".pdf")
                    .setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT)
                    .setPageCount(pageCount(file))
                    .build();
            callback.onLayoutFinished(info, oldAttributes == null || !newAttributes.equals(oldAttributes));
        }

        @Override
        public void onWrite(PageRange[] pages, ParcelFileDescriptor destination,
                            CancellationSignal cancel, WriteResultCallback callback) {
            try (InputStream in = new FileInputStream(file);
                 OutputStream out = new FileOutputStream(destination.getFileDescriptor())) {
                copy(in, out);
                if (cancel.isCanceled()) callback.onWriteCancelled();
                else callback.onWriteFinished(new PageRange[] {PageRange.ALL_PAGES});
            } catch (IOException e) {
                callback.onWriteFailed(e.getMessage());
            }
        }
    }

    // ---- files going out -----------------------------------------------------

    private void exportFinished(File file) {
        // Save PDF of the file Android handed over: the web app names the
        // download after the open file. Other downloads (CSV, Excel, job,
        // reports) are offered as Save to device or Share.
        Opened cur = current;
        if (cur != null && file.getName().equals(cur.name) && looksLikePdf(file)) {
            saveOriginal(cur, file);
        } else {
            offerFile(file.getName(), null, file);
        }
    }

    /** Write Save PDF's bytes over the original, or say why not. */
    private void saveOriginal(Opened cur, File copy) {
        if (!cur.writable) {
            offerFile("Saved as a copy", cur.name + " came to QuantiSheet as a copy, so the "
                    + "original can't be changed. Save it to this device or send it on instead.", copy);
            return;
        }
        io.execute(() -> {
            String error = null;
            try {
                writeOver(cur.uri, copy);
            } catch (Exception e) {
                error = e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
            }
            String failed = error;
            Log.i(TAG, "QS saveOriginal " + cur.name + " " + (failed == null ? "ok" : "failed: " + failed));
            main.post(() -> {
                if (failed != null) {
                    offerFile("Couldn't save over " + cur.name,
                            failed + "\nSave it to this device or send it on instead.", copy);
                    return;
                }
                if (isFinishing()) return;
                new AlertDialog.Builder(this)
                        .setTitle("Saved")
                        .setMessage("Your changes are in " + cur.name + ".")
                        .setPositiveButton("OK", null)
                        .setNeutralButton("Share a copy…", (d, w) -> share(copy))
                        .show();
            });
        });
    }

    private void writeOver(Uri uri, File from) throws IOException {
        ContentResolver cr = getContentResolver();
        OutputStream out;
        try {
            out = cr.openOutputStream(uri, "wt");      // write, cutting off the old contents
        } catch (IOException | RuntimeException firstTry) {
            out = cr.openOutputStream(uri, "rwt");     // some file apps only know this spelling
        }
        if (out == null) throw new IOException("The file can't be written.");
        try (OutputStream o = out; InputStream in = new FileInputStream(from)) {
            copy(in, o);
        }
    }

    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buf = new byte[1 << 16];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        out.flush();
    }

    /** Save to device or Share, for a file the web app made. */
    private void offerFile(String title, String message, File file) {
        if (isFinishing()) return;
        AlertDialog.Builder b = new AlertDialog.Builder(this).setTitle(title);
        if (message != null) {
            b.setMessage(message)
                    .setPositiveButton("Save to device…", (d, w) -> saveAs(file))
                    .setNeutralButton("Share…", (d, w) -> share(file))
                    .setNegativeButton("Cancel", null);
        } else {
            b.setItems(new CharSequence[] {"Save to device…", "Share…"}, (d, which) -> {
                if (which == 0) saveAs(file);
                else share(file);
            }).setNegativeButton("Cancel", null);
        }
        b.show();
    }

    private void saveAs(File file) {
        saveAsSource = file;
        Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType(ExportProvider.mimeFor(file.getName()))
                .putExtra(Intent.EXTRA_TITLE, file.getName());
        try {
            startActivityForResult(i, REQ_SAVE_AS);
        } catch (ActivityNotFoundException e) {
            alert("This device has no file picker to save with. Use Share instead.");
        }
    }

    private void share(File file) {
        Uri uri = ExportProvider.uriFor(this, file);
        Intent send = new Intent(Intent.ACTION_SEND)
                .setType(ExportProvider.mimeFor(file.getName()))
                .putExtra(Intent.EXTRA_STREAM, uri)
                .putExtra(Intent.EXTRA_TITLE, file.getName())
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        send.setClipData(ClipData.newRawUri(file.getName(), uri));
        try {
            startActivity(Intent.createChooser(send, null));
        } catch (ActivityNotFoundException e) {
            alert("No app on this device can take the file.");
        }
    }

    // ---- pickers -------------------------------------------------------------

    /** The web app's Open / Open a PDF: the system file picker, PDFs only. */
    private void pickPdf() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType("application/pdf");
        try {
            startActivityForResult(i, REQ_PICK_PDF);
        } catch (ActivityNotFoundException e) {
            alert("This device has no file picker. Open the PDF from another app with Share or Open with.");
        }
    }

    /** Every other file box of the web app (a spreadsheet, a picture, a job file). */
    private boolean chooseFiles(ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams params) {
        if (fileChooser != null) fileChooser.onReceiveValue(null);
        fileChooser = callback;
        Intent i = new Intent(Intent.ACTION_GET_CONTENT)
                .addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*");
        String[] mimes = mimeTypes(params.getAcceptTypes());
        if (mimes.length == 1) i.setType(mimes[0]);
        else if (mimes.length > 1) i.putExtra(Intent.EXTRA_MIME_TYPES, mimes);
        if (params.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE) {
            i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
        }
        try {
            startActivityForResult(i, REQ_FILE_CHOOSER);
            return true;
        } catch (ActivityNotFoundException e) {
            fileChooser = null;
            alert("This device has no file picker.");
            return false;
        }
    }

    /**
     * What an input's accept list means to Android's picker. If any entry
     * can't be turned into a type (an extension Android doesn't know, such
     * as a job file's), every file is offered instead of hiding the one
     * the person wants.
     */
    static String[] mimeTypes(String[] accept) {
        Set<String> out = new LinkedHashSet<>();
        if (accept != null) {
            for (String entry : accept) {
                for (String raw : entry.split(",")) {
                    String a = raw.trim().toLowerCase(java.util.Locale.ROOT);
                    if (a.isEmpty()) continue;
                    if (a.startsWith(".")) {
                        String m = MimeTypeMap.getSingleton().getMimeTypeFromExtension(a.substring(1));
                        if (m == null) return new String[0];
                        out.add(m);
                    } else if (a.contains("/")) {
                        out.add(a);
                    } else {
                        return new String[0];
                    }
                }
            }
        }
        return out.toArray(new String[0]);
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        Uri uri = result == RESULT_OK && data != null ? data.getData() : null;
        if (request == REQ_PICK_PDF) {
            // the picker gives write access where the file's app allows it;
            // if it doesn't, Save PDF says so and offers a copy
            if (uri != null) receive(uri, true);
        } else if (request == REQ_FILE_CHOOSER) {
            ValueCallback<Uri[]> callback = fileChooser;
            fileChooser = null;
            if (callback == null) return;
            List<Uri> picked = new ArrayList<>();
            if (result == RESULT_OK && data != null) {
                ClipData clip = data.getClipData();
                if (clip != null) {
                    for (int n = 0; n < clip.getItemCount(); n++) picked.add(clip.getItemAt(n).getUri());
                } else if (uri != null) {
                    picked.add(uri);
                }
            }
            callback.onReceiveValue(picked.isEmpty() ? null : picked.toArray(new Uri[0]));
        } else if (request == REQ_SAVE_AS) {
            File from = saveAsSource;
            saveAsSource = null;
            if (uri == null || from == null) return;
            io.execute(() -> {
                String error = null;
                try (OutputStream out = getContentResolver().openOutputStream(uri, "w");
                     InputStream in = new FileInputStream(from)) {
                    if (out == null) throw new IOException("The file can't be written.");
                    copy(in, out);
                } catch (Exception e) {
                    error = e.getMessage() != null ? e.getMessage() : e.getClass().getSimpleName();
                }
                String failed = error;
                Log.i(TAG, "QS saveAs " + from.getName() + " " + (failed == null ? "ok" : "failed: " + failed));
                if (failed != null) {
                    alert("The file couldn't be saved. " + failed);
                } else {
                    main.post(() -> Toast.makeText(this, "Saved " + displayName(uri),
                            Toast.LENGTH_LONG).show());
                }
            });
        }
    }

    // ---- the web view's own callbacks ----------------------------------------

    private final class Client extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            String scheme = url.getScheme() == null ? "" : url.getScheme().toLowerCase(java.util.Locale.ROOT);
            if (!scheme.equals("http") && !scheme.equals("https")) return null;   // blob:, data:
            return assets.respond(url, request.getMethod(), request.isForMainFrame());
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (WebAssets.isOurs(url)) return false;
            // a link out of the app (a web link inside a PDF): the browser
            openOutside(url);
            return true;
        }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            // The page's process was stopped (most often: out of memory on
            // a very large PDF). Start the page again and stay open.
            Log.w(TAG, "QS renderer gone, crashed=" + detail.didCrash());
            if (view == web) {
                root.removeView(web);
                web.destroy();
                web = null;
                current = null;
                buildWebView();
                alert("QuantiSheet had to start again, most likely because this device ran out "
                        + "of memory. Work that wasn't saved is lost.");
            }
            return true;
        }
    }

    private final class Chrome extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                         FileChooserParams params) {
            return chooseFiles(callback, params);
        }

        @Override
        public boolean onConsoleMessage(ConsoleMessage m) {
            if (debuggable) {
                Log.d(TAG, "[console] " + m.message() + " (" + m.sourceId() + ":" + m.lineNumber() + ")");
            }
            return true;
        }
    }

    private void openOutside(Uri url) {
        String scheme = url.getScheme() == null ? "" : url.getScheme().toLowerCase(java.util.Locale.ROOT);
        if (!scheme.equals("http") && !scheme.equals("https") && !scheme.equals("mailto")) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, url).addCategory(Intent.CATEGORY_BROWSABLE));
        } catch (ActivityNotFoundException e) {
            alert("No app on this device can open " + url);
        }
    }

    // ---- About ---------------------------------------------------------------

    /**
     * About, licence notice and the links to this build's source code.
     * PyMuPDF (inside the bundled web app's Python) is under the GNU
     * AGPL-3.0, so everyone who gets the app must be able to get the exact
     * source of the build they have. Each build's source is a public tag on
     * Jondou6/quantisheet-source: v&lt;version&gt;-android.&lt;build&gt;.
     */
    private void showAbout() {
        if (isFinishing()) return;
        String version = "?";
        long build = 0;
        try {
            PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0);
            version = info.versionName.replace("-debug", "");
            build = Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : legacyVersionCode(info);
        } catch (PackageManager.NameNotFoundException ignored) {
            // can't happen for the app's own package
        }
        String webVersion = assets.webVersion();
        String appTag = "v" + version + "-android." + build;
        String html = "<p><b>App</b> " + esc(version) + " (" + build + ")<br>"
                + "<b>Web build</b> " + esc(webVersion) + "</p>"
                + "<p><b>Source code (AGPL-3.0)</b><br>"
                + "QuantiSheet includes PyMuPDF, which is licensed under the GNU Affero General "
                + "Public License version 3 (AGPL-3.0). You can get the complete source code of "
                + "this build, free, at the links below, and use, change and share it under "
                + "that licence.</p>"
                + "<p><a href=\"" + SOURCE_REPO + "/tree/" + esc(appTag) + "\">Source code of this app build ("
                + esc(appTag) + ")</a></p>"
                + "<p><a href=\"" + SOURCE_REPO + "/tree/v" + esc(webVersion) + "\">Source code of the web build (v"
                + esc(webVersion) + ")</a></p>"
                + "<p><a href=\"https://www.gnu.org/licenses/agpl-3.0.html\">GNU AGPL-3.0 licence text</a></p>"
                + "<p><b>Other open-source parts</b><br>"
                + "PDF.js (Apache-2.0), pdf-lib (MIT), Pyodide (MPL-2.0), Python (PSF), "
                + "openpyxl (MIT), NumPy (BSD), OpenCV (Apache-2.0). Their licence texts are in "
                + "the source code above.</p>"
                + "<p>QuantiSheet uses no network connection. Your plans stay on this device.</p>";
        TextView text = new TextView(this);
        text.setText(Html.fromHtml(html, Html.FROM_HTML_MODE_COMPACT));
        text.setMovementMethod(LinkMovementMethod.getInstance());
        text.setTextSize(15);
        int pad = Math.round(20 * getResources().getDisplayMetrics().density);
        text.setPadding(pad, pad / 2, pad, 0);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(text);
        new AlertDialog.Builder(this)
                .setTitle("About QuantiSheet")
                .setView(scroll)
                .setPositiveButton("Done", null)
                .show();
    }

    @SuppressWarnings("deprecation")
    private static long legacyVersionCode(PackageInfo info) {
        return info.versionCode;               // Android 8.0 and 8.1
    }

    private static String esc(String s) {
        return Html.escapeHtml(s);
    }

    // ---- small things --------------------------------------------------------

    private void alert(String message) {
        main.post(() -> {
            if (isFinishing()) return;
            new AlertDialog.Builder(this)
                    .setTitle("QuantiSheet")
                    .setMessage(message)
                    .setPositiveButton("OK", null)
                    .show();
        });
    }

    static void deleteTree(File dir, boolean andItself) {
        File[] kids = dir.listFiles();
        if (kids != null) {
            for (File k : kids) {
                if (k.isDirectory()) deleteTree(k, true);
                else k.delete();
            }
        }
        if (andItself) dir.delete();
    }
}
