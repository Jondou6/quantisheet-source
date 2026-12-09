package com.quantisheet.app;

import android.content.res.AssetManager;
import android.net.Uri;
import android.webkit.WebResourceResponse;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;

/**
 * Serves the bundled web build (assets/web) to the web view as
 * https://appassets.androidplatform.net/..., the address Android keeps for
 * an app's own files. A real https origin means fetch(), ES modules, the
 * PDF.js worker and WebAssembly work, and the web app's "Recent jobs"
 * (IndexedDB) stay between launches. Nothing is fetched from the network:
 * the app has no INTERNET permission, and any other address is refused
 * here as well.
 *
 * The page bridge (assets/native) is added to the viewer page as its first
 * script, so it runs before the web app's own scripts, as the iPhone and
 * iPad app's bridge does.
 */
final class WebAssets {
    static final String HOST = "appassets.androidplatform.net";
    static final String ORIGIN = "https://" + HOST;
    static final String START_URL = ORIGIN + "/pdfjs/web/viewer.html";
    static final String BRIDGE_PATH = "/_qsnative/bridge.js";
    /** debug builds only: a sample PDF from the debug assets */
    static final String SAMPLE_PREFIX = "/_qsnative/sample/";

    private static final String BRIDGE_TAG = "<script src=\"" + BRIDGE_PATH + "\"></script>";

    private final AssetManager assets;

    WebAssets(AssetManager assets) {
        this.assets = assets;
    }

    static boolean isOurs(Uri url) {
        return url != null && "https".equalsIgnoreCase(url.getScheme())
                && HOST.equalsIgnoreCase(url.getHost());
    }

    /** Is the bundled web build inside this app? */
    boolean bundleAvailable() {
        try (InputStream in = assets.open("web/pdfjs/web/viewer.html")) {
            return in.read() >= 0;
        } catch (IOException e) {
            return false;
        }
    }

    /** The bundled web build's version (web/version.json), e.g. 1.1.60-w6p. */
    String webVersion() {
        try (InputStream in = assets.open("web/version.json")) {
            String text = new String(readAll(in), StandardCharsets.UTF_8);
            return new org.json.JSONObject(text).optString("version", "?");
        } catch (Exception e) {
            return "?";
        }
    }

    WebResourceResponse respond(Uri url, String method, boolean mainFrame) {
        if (!isOurs(url)) {
            // http(s) to anywhere else: refused (data: and blob: never get here)
            return plain(403, "Forbidden", "QuantiSheet does not use the network.");
        }
        if (method != null && !"GET".equalsIgnoreCase(method) && !"HEAD".equalsIgnoreCase(method)) {
            return plain(405, "Method Not Allowed", "Method not allowed");
        }
        String path = url.getPath();
        if (path == null || path.isEmpty() || "/".equals(path)) path = "/index.html";
        if (BRIDGE_PATH.equals(path)) return bridgeScript();
        String rel = cleanPath(path);
        if (rel == null) return plain(404, "Not Found", "Not found");
        String ext = extension(rel);
        try {
            InputStream in = open("web/" + rel);
            if (in == null) return plain(404, "Not Found", "Not found");
            String mime = mimeType(ext);
            if (mainFrame && (ext.equals("html") || ext.equals("htm"))) {
                byte[] page = withBridge(readAll(in));
                in.close();
                in = new ByteArrayInputStream(page);
            }
            return response(200, "OK", mime, in);
        } catch (IOException e) {
            return plain(404, "Not Found", "Not found");
        }
    }

    /** A file, or a folder's index.html; null when there is neither. */
    private InputStream open(String assetPath) {
        try {
            return assets.open(assetPath, AssetManager.ACCESS_STREAMING);
        } catch (IOException notAFile) {
            try {
                return assets.open(assetPath.replaceAll("/+$", "") + "/index.html",
                        AssetManager.ACCESS_STREAMING);
            } catch (IOException none) {
                return null;
            }
        }
    }

    /** "/pdfjs/web/viewer.html" becomes "pdfjs/web/viewer.html"; null if unsafe. */
    static String cleanPath(String path) {
        StringBuilder out = new StringBuilder();
        for (String part : path.split("/")) {
            if (part.isEmpty()) continue;
            if (part.equals("..") || part.equals(".") || part.indexOf('\\') >= 0) return null;
            if (out.length() > 0) out.append('/');
            out.append(part);
        }
        String rel = out.toString();
        if (rel.isEmpty() || rel.startsWith("_qsnative")) return null;
        return rel;
    }

    static String extension(String rel) {
        int slash = rel.lastIndexOf('/');
        int dot = rel.lastIndexOf('.');
        return dot > slash ? rel.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
    }

    /** The same table as the iPhone and iPad app (BundledWebSchemeHandler). */
    static String mimeType(String ext) {
        switch (ext) {
            case "html": case "htm": return "text/html";
            case "js": case "mjs": return "text/javascript";
            case "css": return "text/css";
            case "json": case "ftl": return "application/json";
            case "wasm": return "application/wasm";
            case "svg": return "image/svg+xml";
            case "png": return "image/png";
            case "gif": return "image/gif";
            case "jpg": case "jpeg": return "image/jpeg";
            case "pdf": return "application/pdf";
            case "zip": case "whl": return "application/zip";
            case "ttf": return "font/ttf";
            case "md": case "txt": case "": return "text/plain";
            default: return "application/octet-stream";
        }
    }

    private static boolean isText(String mime) {
        return mime.startsWith("text/") || mime.equals("application/json")
                || mime.equals("image/svg+xml");
    }

    /** The viewer page with the bridge as its first script. */
    static byte[] withBridge(byte[] html) {
        String page = new String(html, StandardCharsets.UTF_8);
        if (page.contains(BRIDGE_PATH)) return html;
        java.util.regex.Matcher m = java.util.regex.Pattern
                .compile("<head[^>]*>", java.util.regex.Pattern.CASE_INSENSITIVE).matcher(page);
        if (m.find()) {
            page = page.substring(0, m.end()) + "\n" + BRIDGE_TAG + page.substring(m.end());
        } else {
            page = BRIDGE_TAG + "\n" + page;
        }
        return page.getBytes(StandardCharsets.UTF_8);
    }

    /** android-shim.js, then the bridge shared with the iPhone and iPad app. */
    private WebResourceResponse bridgeScript() {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        for (String name : new String[] {"native/android-shim.js", "native/native-bridge.js",
                                         "native/android-after.js"}) {
            byte[] part;
            try (InputStream in = assets.open(name)) {
                part = readAll(in);
            } catch (IOException e) {
                part = ("console.error('QuantiSheet: missing " + name + "');")
                        .getBytes(StandardCharsets.UTF_8);
            }
            out.write(part, 0, part.length);
            out.write('\n');
        }
        return response(200, "OK", "text/javascript", new ByteArrayInputStream(out.toByteArray()));
    }

    static WebResourceResponse response(int status, String reason, String mime, InputStream body) {
        Map<String, String> headers = new HashMap<>();
        headers.put("Cache-Control", "no-cache");
        headers.put("Access-Control-Allow-Origin", "*");
        headers.put("X-Content-Type-Options", "nosniff");
        return new WebResourceResponse(mime, isText(mime) ? "utf-8" : null, status, reason,
                headers, body);
    }

    static WebResourceResponse plain(int status, String reason, String text) {
        return response(status, reason, "text/plain",
                new ByteArrayInputStream(text.getBytes(StandardCharsets.UTF_8)));
    }

    static byte[] readAll(InputStream in) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[65536];
        int n;
        while ((n = in.read(buf)) > 0) out.write(buf, 0, n);
        return out.toByteArray();
    }
}
