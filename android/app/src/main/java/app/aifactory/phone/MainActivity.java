package app.aifactory.phone;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Insets;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.Uri;
import android.net.http.SslCertificate;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.SslErrorHandler;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;
import java.io.OutputStream;
import java.security.GeneralSecurityException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * A window on the factory that runs on the person's computer. The phone holds no AI, no chats and
 * no company keys: only the computer's address, its certificate's fingerprint and this phone's token.
 */
public final class MainActivity extends Activity {
    private static final String COOKIE = "__Host-factory";
    private static final int PICK_FILES = 1;
    private static final int SAVE_FILE = 2;
    private static final int MOST_BYTES = 2_000_000;

    private final ExecutorService background = Executors.newSingleThreadExecutor();
    private Keep keep;
    private WebView web;
    private FrameLayout webBox;
    private View pairView;
    private View offlineView;
    private EditText addressField;
    private EditText codeField;
    private TextView problemText;
    private View connectButton;
    private ValueCallback<Uri[]> picking;
    private String savingPath;
    private boolean failed;
    private ConnectivityManager.NetworkCallback network;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.activity_main);
        keep = new Keep(this);
        webBox = findViewById(R.id.web_box);
        pairView = findViewById(R.id.pair);
        offlineView = findViewById(R.id.offline);
        addressField = findViewById(R.id.address);
        codeField = findViewById(R.id.code);
        problemText = findViewById(R.id.pair_problem);
        connectButton = findViewById(R.id.connect);

        connectButton.setOnClickListener(v -> connect());
        codeField.setOnEditorActionListener((v, action, event) -> {
            if (action != EditorInfo.IME_ACTION_DONE) return false;
            connect();
            return true;
        });
        findViewById(R.id.retry).setOnClickListener(v -> openFactory(null));
        findViewById(R.id.other).setOnClickListener(v -> askToPair(null));
        keepClearOfBars(findViewById(R.id.root));
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, this::goBack);
        }

        if (state != null) savingPath = state.getString("saving");
        openFactory(state == null ? null : state.getString("place"));
    }

    /** From Android 15 on, apps draw behind the status bar and the keyboard unless they step aside. */
    private void keepClearOfBars(View root) {
        if (Build.VERSION.SDK_INT < 30) return; // older versions do this by themselves
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets space = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            view.setPadding(space.left, space.top, space.right, space.bottom);
            return WindowInsets.CONSUMED;
        });
    }

    // ---- Connecting to a computer ----

    private void askToPair(String problem) {
        closeWeb();
        show(pairView);
        if (keep.origin() != null && addressField.length() == 0) {
            addressField.setText(keep.origin().substring("https://".length()));
        }
        say(problem);
    }

    private void say(String problem) {
        problemText.setText(problem);
        problemText.setVisibility(problem == null ? View.GONE : View.VISIBLE);
    }

    private void connect() {
        if (!connectButton.isEnabled()) return;
        String origin = Pairing.origin(addressField.getText().toString());
        String code = Pairing.tidyCode(codeField.getText().toString());
        if (origin == null) { say("That address doesn't look right. It should look like 192.168.1.20:8443."); return; }
        if (code == null) { say("The code has 16 letters and numbers. Check it on the computer."); return; }
        say(getString(R.string.pair_working));
        connectButton.setEnabled(false);
        String phoneName = Build.MANUFACTURER + " " + Build.MODEL;
        background.execute(() -> {
            String problem = null;
            try {
                Pinned.Paired paired = Pinned.pair(origin, code, phoneName);
                keep.save(origin, paired.fingerprint, paired.token);
            } catch (Pinned.WrongComputer e) {
                problem = "The code doesn't belong to the computer at this address, so nothing was sent. Check both.";
            } catch (Pinned.Refused e) {
                problem = e.getMessage();
            } catch (IOException e) {
                problem = "No factory answered there. Check the address, that phone access is on, and that both are on the same Wi-Fi.";
            } catch (GeneralSecurityException e) {
                problem = "This phone couldn't store the connection safely. Restart the phone and try again.";
            }
            String result = problem;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                connectButton.setEnabled(true);
                if (result != null) { say(result); return; }
                codeField.setText("");
                say(null);
                openFactory(null);
            });
        });
    }

    // ---- Showing the factory ----

    /** Open the factory, at a place such as "#chat/123" when the app was restarted there. */
    private void openFactory(String place) {
        String token = keep.token();
        if (token == null) { askToPair(null); return; }
        failed = false;
        if (web == null) makeWeb();
        String origin = keep.origin();
        String current = web.getUrl();
        String spot = place != null ? place : current != null && current.contains("#") ? current.substring(current.indexOf('#')) : "";
        CookieManager.getInstance().setCookie(origin,
                COOKIE + "=" + token + "; Path=/; Secure; HttpOnly; SameSite=Strict",
                done -> { if (web != null) web.loadUrl(origin + "/" + spot); });
    }

    @SuppressLint("SetJavaScriptEnabled") // the page is the factory's own, from the paired computer only
    private void makeWeb() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.page));
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true); // remembers light or dark
        settings.setAllowFileAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setGeolocationEnabled(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Files());
        web.setDownloadListener((url, agent, disposition, type, length) -> saveFile(url, disposition, type));
        webBox.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void closeWeb() {
        if (web == null) return;
        webBox.removeView(web);
        web.destroy();
        web = null;
    }

    private void show(View wanted) {
        for (View view : new View[] {webBox, pairView, offlineView}) {
            view.setVisibility(view == wanted ? View.VISIBLE : View.GONE);
        }
    }

    private void showOffline(int words) {
        failed = true;
        ((TextView) findViewById(R.id.offline_text)).setText(words);
        show(offlineView);
    }

    private boolean isFactory(Uri uri) {
        Uri home = Uri.parse(keep.origin());
        return "https".equals(uri.getScheme()) && home.getHost().equalsIgnoreCase(uri.getHost())
                && home.getPort() == uri.getPort();
    }

    private final class Pages extends WebViewClient {
        /** Certificates aren't signed by anyone known here, so this always asks. Only the paired one gets in. */
        @SuppressLint("WebViewClientOnReceivedSslError")
        @Override
        public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
            byte[] certificate = raw(error.getCertificate());
            if (certificate != null && isFactory(Uri.parse(error.getUrl()))
                    && Pairing.same(Pairing.fingerprint(certificate), keep.fingerprint())) {
                handler.proceed();
            } else {
                handler.cancel();
                showOffline(R.string.wrong_certificate);
            }
        }

        private byte[] raw(SslCertificate certificate) {
            Bundle bundle = SslCertificate.saveState(certificate);
            return bundle == null ? null : bundle.getByteArray("x509-certificate");
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (isFactory(uri)) return false;
            // Links to other sites open in the phone's browser. Nothing else opens at all.
            if ("https".equals(uri.getScheme()) || "http".equals(uri.getScheme())) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException e) {
                    toast(R.string.no_app);
                }
            }
            return true;
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame() && !failed) showOffline(R.string.offline_text);
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse reply) {
            if (reply.getStatusCode() == 401 && isFactory(request.getUrl())) {
                keep.forget();
                view.post(() -> askToPair(getString(R.string.removed)));
            } else if (request.isForMainFrame()) {
                showOffline(R.string.offline_text);
            }
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap icon) { failed = false; }

        @Override
        public void onPageFinished(WebView view, String url) { if (!failed) show(webBox); }

        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            closeWeb(); // Android took the memory back, so start the page again
            openFactory(null);
            return true;
        }
    }

    // ---- Files ----

    private final class Files extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (picking != null) picking.onReceiveValue(null);
            picking = callback;
            // Many phones don't know .md files and call them "octet-stream". The page and the
            // computer check the name and the contents.
            Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("*/*")
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"text/*", "application/octet-stream"})
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            try {
                startActivityForResult(pick, PICK_FILES);
            } catch (ActivityNotFoundException e) {
                picking = null;
                toast(R.string.no_app);
                return false;
            }
            return true;
        }
    }

    private void saveFile(String url, String disposition, String type) {
        Uri uri = Uri.parse(url);
        if (!isFactory(uri)) return;
        savingPath = uri.getEncodedPath();
        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("application/octet-stream") // keeps the name's own ending, .md included
                .putExtra(Intent.EXTRA_TITLE, URLUtil.guessFileName(url, disposition, null));
        try {
            startActivityForResult(save, SAVE_FILE);
        } catch (ActivityNotFoundException e) {
            toast(R.string.no_app);
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_FILES && picking != null) {
            picking.onReceiveValue(result == RESULT_OK ? picked(data) : null);
            picking = null;
        } else if (request == SAVE_FILE && result == RESULT_OK && data != null && data.getData() != null
                && savingPath != null) {
            Uri target = data.getData();
            String path = savingPath, origin = keep.origin(), token = keep.token(), mark = keep.fingerprint();
            savingPath = null;
            background.execute(() -> {
                boolean saved = false;
                try (OutputStream out = getContentResolver().openOutputStream(target, "wt")) {
                    if (out != null && token != null) {
                        Pinned.download(origin, path, token, COOKIE, mark, out, MOST_BYTES);
                        saved = true;
                    }
                } catch (IOException | SecurityException e) {
                    // said below, without the file's name or contents
                }
                int words = saved ? R.string.saved : R.string.not_saved;
                runOnUiThread(() -> toast(words));
            });
        }
    }

    private static Uri[] picked(Intent data) {
        if (data == null) return null;
        ClipData several = data.getClipData();
        if (several == null) return data.getData() == null ? null : new Uri[] {data.getData()};
        Uri[] all = new Uri[several.getItemCount()];
        for (int i = 0; i < all.length; i++) all[i] = several.getItemAt(i).getUri();
        return all;
    }

    private void toast(int words) { Toast.makeText(this, words, Toast.LENGTH_LONG).show(); }

    // ---- Coming and going ----

    @Override
    protected void onStart() {
        super.onStart();
        network = new ConnectivityManager.NetworkCallback() {
            @Override
            public void onAvailable(Network found) {
                runOnUiThread(() -> { if (offlineView.getVisibility() == View.VISIBLE) openFactory(null); });
            }
        };
        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(network);
    }

    @Override
    protected void onStop() {
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(network);
        CookieManager.getInstance().flush();
        super.onStop();
    }

    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        String url = web == null ? null : web.getUrl();
        if (url != null && url.contains("#")) state.putString("place", url.substring(url.indexOf('#')));
        state.putString("saving", savingPath);
    }

    @Override
    protected void onDestroy() {
        closeWeb();
        background.shutdown();
        super.onDestroy();
    }

    private void goBack() {
        if (web != null && webBox.getVisibility() == View.VISIBLE && web.canGoBack()) web.goBack();
        else finish();
    }

    @Override
    @SuppressWarnings("deprecation") // for Android 12 and older
    public void onBackPressed() { goBack(); }
}
