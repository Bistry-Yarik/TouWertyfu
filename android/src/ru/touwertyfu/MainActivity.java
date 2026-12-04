package ru.touwertyfu;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.AssetFileDescriptor;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final String START_URL = "https://" + HOST + "/index.html";
    private static final int PICK_FILE = 1;
    private static final int SAVE_FILE = 2;
    private static final Pattern RANGE = Pattern.compile("bytes=(\\d*)-(\\d*)");
    private static final Pattern ASSET_PATH = Pattern.compile(
        "/(?:index\\.html|logo\\.png|(?:levels|music)/[a-z0-9-]+\\.(?:json|mp4|wav))");

    private WebView web;
    private ValueCallback<Uri[]> filePicker;
    private String pendingExport;

    @Override
    @SuppressLint("SetJavaScriptEnabled")
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(0xff101024);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.addJavascriptInterface(new LevelExporter(), "TouWertyfuAndroid");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                return !isAppOrigin(request.getUrl());
            }

            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                Uri uri = request.getUrl();
                String path = uri.getPath();
                if (!isAppOrigin(uri) || path == null || !ASSET_PATH.matcher(path).matches()) {
                    return error(404, "Not Found", Collections.emptyMap());
                }
                return serveAsset(path.substring(1), request.getRequestHeaders());
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback,
                                             FileChooserParams params) {
                if (filePicker != null) filePicker.onReceiveValue(null);
                filePicker = callback;
                Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*");
                if (!params.isCaptureEnabled()) {
                    String[] types = params.getAcceptTypes();
                    // Android providers cannot consistently filter by the .twf extension.
                    if (types.length > 0 && !types[0].startsWith(".")) {
                        picker.putExtra(Intent.EXTRA_MIME_TYPES, types);
                    }
                }
                try {
                    startActivityForResult(picker, PICK_FILE);
                } catch (ActivityNotFoundException unavailable) {
                    filePicker.onReceiveValue(null);
                    filePicker = null;
                }
                return true;
            }
        });
        setContentView(web);
        web.loadUrl(START_URL);
    }

    private static boolean isAppOrigin(Uri uri) {
        return "https".equals(uri.getScheme()) && HOST.equals(uri.getHost()) && uri.getPort() == -1;
    }

    private WebResourceResponse serveAsset(String path, Map<String, String> headers) {
        if (path.endsWith(".mp4") || path.endsWith(".wav")) {
            String mime = path.endsWith(".mp4") ? "video/mp4" : "audio/wav";
            String range = null;
            for (Map.Entry<String, String> header : headers.entrySet()) {
                if ("Range".equalsIgnoreCase(header.getKey())) range = header.getValue();
            }
            return serveMedia(path, mime, range);
        }
        String mime = path.endsWith(".html") ? "text/html"
            : path.endsWith(".png") ? "image/png" : "application/json";
        try {
            return new WebResourceResponse(mime, path.endsWith(".png") ? null : "UTF-8",
                getAssets().open(path));
        } catch (IOException missing) {
            return error(404, "Not Found", Collections.emptyMap());
        }
    }

    private WebResourceResponse serveMedia(String path, String mime, String range) {
        try {
            AssetFileDescriptor media = getAssets().openFd(path);
            try {
                long size = media.getLength();
                long start = 0;
                long end = size - 1;
                if (range != null) {
                    Matcher matcher = RANGE.matcher(range);
                    if (matcher.matches()) {
                        String first = matcher.group(1);
                        String last = matcher.group(2);
                        if (first.isEmpty() && !last.isEmpty()) {
                            start = size - Math.min(size, Long.parseLong(last));
                        } else if (!first.isEmpty()) {
                            start = Long.parseLong(first);
                            if (!last.isEmpty()) end = Math.min(end, Long.parseLong(last));
                        } else {
                            start = size;
                        }
                    } else {
                        start = size;
                    }
                    if (start >= size || end < start) {
                        media.close();
                        return error(416, "Range Not Satisfiable",
                            Collections.singletonMap("Content-Range", "bytes */" + size));
                    }
                }
                long length = end - start + 1;
                InputStream source = media.createInputStream();
                if (start > 0 && source.skip(start) != start) throw new IOException("Cannot seek");
                Map<String, String> responseHeaders = new HashMap<>();
                responseHeaders.put("Accept-Ranges", "bytes");
                responseHeaders.put("Content-Length", Long.toString(length));
                if (range != null) {
                    responseHeaders.put("Content-Range", "bytes " + start + "-" + end + "/" + size);
                }
                return new WebResourceResponse(mime, null, range == null ? 200 : 206,
                    range == null ? "OK" : "Partial Content", responseHeaders,
                    new MediaStream(source, length));
            } catch (NumberFormatException invalidRange) {
                long size = media.getLength();
                media.close();
                return error(416, "Range Not Satisfiable",
                    Collections.singletonMap("Content-Range", "bytes */" + size));
            } catch (IOException failure) {
                media.close();
                throw failure;
            }
        } catch (IOException missing) {
            return error(404, "Not Found", Collections.emptyMap());
        }
    }

    private static WebResourceResponse error(int code, String reason, Map<String, String> headers) {
        return new WebResourceResponse("text/plain", "UTF-8", code, reason, headers,
            new ByteArrayInputStream(new byte[0]));
    }

    private static final class MediaStream extends FilterInputStream {
        private long remaining;

        MediaStream(InputStream stream, long length) {
            super(stream);
            remaining = length;
        }

        @Override
        public int read() throws IOException {
            if (remaining == 0) return -1;
            int value = in.read();
            if (value >= 0) remaining--;
            return value;
        }

        @Override
        public int read(byte[] buffer, int offset, int count) throws IOException {
            if (count == 0) return 0;
            if (remaining == 0) return -1;
            int total = in.read(buffer, offset, (int) Math.min(remaining, count));
            if (total > 0) remaining -= total;
            return total;
        }
    }

    private final class LevelExporter {
        @JavascriptInterface
        public void saveLevel(String filename, String json) {
            runOnUiThread(() -> {
                if (pendingExport != null) return;
                pendingExport = json;
                Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT)
                    .addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/octet-stream")
                    .putExtra(Intent.EXTRA_TITLE, filename);
                try {
                    startActivityForResult(save, SAVE_FILE);
                } catch (ActivityNotFoundException unavailable) {
                    pendingExport = null;
                    Toast.makeText(MainActivity.this, "Нет приложения для сохранения файла",
                        Toast.LENGTH_SHORT).show();
                }
            });
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILE && filePicker != null) {
            ValueCallback<Uri[]> callback = filePicker;
            filePicker = null;
            callback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
        }
        if (request == SAVE_FILE) {
            String json = pendingExport;
            pendingExport = null;
            if (result == RESULT_OK && data != null && data.getData() != null && json != null) {
                Uri target = data.getData();
                new Thread(() -> {
                    try (OutputStream stream = getContentResolver().openOutputStream(target)) {
                        if (stream == null) throw new IOException("No stream");
                        stream.write(json.getBytes(StandardCharsets.UTF_8));
                    } catch (IOException | SecurityException failure) {
                        runOnUiThread(() -> Toast.makeText(this, "Не удалось сохранить уровень",
                            Toast.LENGTH_SHORT).show());
                    }
                }).start();
            }
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        web.onPause();
        web.evaluateJavascript("pauseBackground()", null);
    }

    @Override
    protected void onResume() {
        super.onResume();
        web.onResume();
        web.evaluateJavascript("if(typeof resumeBackground==='function')resumeBackground()", null);
    }

    @Override
    public void onBackPressed() {
        web.evaluateJavascript(
            "if(typeof mode==='undefined')false;"
            + "else if(mode){document.getElementById('stop').click();true;}"
            + "else if(levelPreview){list(selectedDifficulty);true;}"
            + "else if(selectedDifficulty){list('');true;}"
            + "else if(document.getElementById('menu').classList.contains('subscreen')){home();true;}"
            + "else false;", handled -> {
                if (!"true".equals(handled)) super.onBackPressed();
            });
    }
}
