package app.aifactory.phone;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.UiModeManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Insets;
import android.graphics.drawable.AnimatedVectorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Base64;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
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
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;
import java.io.OutputStream;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * A window on the factory. It runs inside this app (see Engine), or, when the person chooses that,
 * on their computer. Then the phone only keeps the computer's address, its certificate's
 * fingerprint and this phone's token.
 */
public final class MainActivity extends Activity {
    private static final String COOKIE = "__Host-factory";
    private static final String LOCAL_COOKIE = "factory"; // see backend/on_phone.py
    private static final String SWITCH = "/switch-place";
    private static final int PICK_FILES = 1;
    private static final int SAVE_FILE = 2;
    private static final int MOST_BYTES = 2_000_000;

    private final ExecutorService background = Executors.newSingleThreadExecutor();
    private Keep keep;
    private WebView web;
    private FrameLayout webBox;
    private View splash;
    private View startingView;
    private View pairView;
    private View offlineView;
    private EditText addressField;
    private EditText codeField;
    private TextView problemText;
    private View connectButton;
    private ValueCallback<Uri[]> picking;
    private String savingPath;
    private boolean failed;
    private boolean onComputer;
    private String shownOrigin;
    private Tunnel tunnel; // the way to a paired computer, while one is used
    private ConnectivityManager.NetworkCallback network;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setContentView(R.layout.activity_main);
        keep = new Keep(this);
        dress(keep.look().isEmpty() ? (getResources().getConfiguration().uiMode
                & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES : keep.look().equals("dark"));
        showSplash();
        webBox = findViewById(R.id.web_box);
        startingView = findViewById(R.id.starting);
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
        findViewById(R.id.alone).setOnClickListener(v -> usePhone());
        keepClearOfBars(findViewById(R.id.root));
        if (Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(0, this::goBack);
        }

        onComputer = keep.usesComputer();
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

    // ---- The splash screen, and light or dark ----

    private void showSplash() {
        splash = findViewById(R.id.splash);
        ImageView picture = findViewById(R.id.splash_picture);
        View name = findViewById(R.id.splash_name);
        float place = name.getTranslationY(), dp = getResources().getDisplayMetrics().density;
        name.setAlpha(0);
        name.setTranslationY(place + 10 * dp);
        Runnable nameComes = () -> name.animate().alpha(1).translationY(place).setDuration(280).start();
        if (Build.VERSION.SDK_INT >= 31) {
            // Android shows the moving picture first. This one stands still, right behind it.
            picture.setImageResource(R.drawable.splash_art);
            splash.postDelayed(nameComes, 500); // also when Android left its own splash screen out
            getSplashScreen().setOnExitAnimationListener(view -> {
                long moving = 0;
                if (view.getIconAnimationStart() != null && view.getIconAnimationDuration() != null) {
                    moving = view.getIconAnimationDuration().toMillis() + view.getIconAnimationStart().toEpochMilli()
                            - System.currentTimeMillis();
                }
                view.postDelayed(view::remove, Math.max(0, Math.min(moving, 700)));
            });
        } else {
            AnimatedVectorDrawable moving = (AnimatedVectorDrawable) getDrawable(R.drawable.splash_icon);
            picture.setImageDrawable(moving);
            moving.start();
            splash.postDelayed(nameComes, 400);
        }
        // Only said when it takes long, as on the first start.
        splash.postDelayed(() -> findViewById(R.id.splash_wait).setVisibility(View.VISIBLE), 2500);
    }

    /** Let the page show. It never waits for the splash screen, only the other way round. */
    private void endSplash() {
        if (splash == null) return;
        View going = splash;
        splash = null;
        going.setClickable(false);
        going.animate().alpha(0).setDuration(240).withEndAction(() -> going.setVisibility(View.GONE)).start();
    }

    /** The colors around the page: Android's bars, and what shows while a page loads. */
    private void dress(boolean dark) {
        Configuration look = new Configuration(getResources().getConfiguration());
        look.uiMode = (look.uiMode & ~Configuration.UI_MODE_NIGHT_MASK)
                | (dark ? Configuration.UI_MODE_NIGHT_YES : Configuration.UI_MODE_NIGHT_NO);
        var colors = createConfigurationContext(look);
        int sky = colors.getColor(R.color.sky), page = colors.getColor(R.color.page);
        findViewById(R.id.window).setBackground(
                new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, new int[] {sky, page, page}));
        if (web != null) web.setBackgroundColor(sky);
        if (Build.VERSION.SDK_INT >= 30) {
            int bars = WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS
                    | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
            getWindow().getDecorView().post(() -> {
                WindowInsetsController control = getWindow().getInsetsController();
                if (control != null) control.setSystemBarsAppearance(dark ? 0 : bars, bars);
            });
        } else {
            getWindow().getDecorView().setSystemUiVisibility(dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        }
        getWindow().setStatusBarColor(sky);
        getWindow().setNavigationBarColor(Build.VERSION.SDK_INT >= 30 ? page : 0xFF000000);
    }

    /** The little that the page may ask of the app. Only the factory's own page is ever shown here. */
    private final class Bridge {
        /** The page is drawn, so the splash screen can go. */
        @JavascriptInterface
        public void ready() { runOnUiThread(MainActivity.this::endSplash); }

        /** "light", "dark" or "". The page can't remember this itself, because its address changes. */
        @JavascriptInterface
        public String chosen() { return keep.look(); }

        @JavascriptInterface
        public void look(String theme, boolean chosen) {
            boolean dark = "dark".equals(theme);
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                dress(dark);
                String wanted = !chosen ? "" : dark ? "dark" : "light";
                if (wanted.equals(keep.look())) return;
                keep.look(wanted);
                // So that Android's splash screen is light or dark the next time too.
                if (Build.VERSION.SDK_INT >= 31) {
                    getSystemService(UiModeManager.class).setApplicationNightMode(!chosen ? UiModeManager.MODE_NIGHT_AUTO
                            : dark ? UiModeManager.MODE_NIGHT_YES : UiModeManager.MODE_NIGHT_NO);
                }
            });
        }
    }

    // ---- Connecting to a computer, or not ----

    private void usePhone() {
        onComputer = false;
        keep.useComputer(false);
        closeWeb();
        openFactory(null);
    }

    private void switchPlace() {
        if (onComputer) usePhone();
        else if (keep.token() != null) { useComputer(); openFactory(null); }
        else askToPair(null);
    }

    private void useComputer() {
        onComputer = true;
        keep.useComputer(true);
        closeWeb();
    }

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
                useComputer();
                openFactory(null);
            });
        });
    }

    // ---- Showing the factory ----

    /** Open the factory, at a place such as "#chat/123" when the app was restarted there. */
    private void openFactory(String place) {
        if (!onComputer) { openLocal(place); return; }
        String token = keep.token();
        if (token == null) { askToPair(null); return; }
        String origin = keep.origin(), mark = keep.fingerprint(), secret = LOCAL_COOKIE + "=" + newSecret();
        background.execute(() -> {
            Tunnel made = null;
            try {
                made = new Tunnel(origin, mark, secret, COOKIE + "=" + token, () -> runOnUiThread(() -> {
                    if (!isDestroyed() && onComputer) showOffline(R.string.wrong_certificate);
                }));
            } catch (IOException e) {
                // said below
            }
            Tunnel ready = made;
            runOnUiThread(() -> {
                if (isDestroyed() || !onComputer) { if (ready != null) ready.close(); return; }
                if (ready == null) { showOffline(R.string.offline_text); return; }
                closeTunnel();
                tunnel = ready;
                load(ready.origin, secret + "; Path=/; HttpOnly; SameSite=Strict", place);
            });
        });
    }

    private static String newSecret() {
        byte[] raw = new byte[32];
        new SecureRandom().nextBytes(raw);
        return Base64.encodeToString(raw, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    private void closeTunnel() {
        if (tunnel != null) tunnel.close();
        tunnel = null;
    }

    private void openLocal(String place) {
        findViewById(R.id.starting_wheel).setVisibility(View.VISIBLE);
        ((TextView) findViewById(R.id.starting_text)).setText(R.string.starting);
        if (Engine.door() == null && splash == null) show(startingView);
        Engine.start(this, door -> {
            if (isDestroyed() || onComputer) return;
            if (door == null) {
                findViewById(R.id.starting_wheel).setVisibility(View.GONE);
                ((TextView) findViewById(R.id.starting_text)).setText(R.string.start_failed);
                show(startingView);
                return;
            }
            load(door.origin, LOCAL_COOKIE + "=" + door.secret + "; Path=/; HttpOnly; SameSite=Strict", place);
        });
    }

    private void load(String origin, String cookie, String place) {
        failed = false;
        if (web == null) makeWeb();
        shownOrigin = origin;
        String current = web.getUrl();
        String spot = place != null ? place : current != null && current.contains("#") ? current.substring(current.indexOf('#')) : "";
        CookieManager.getInstance().setCookie(origin, cookie,
                done -> { if (web != null) { web.loadUrl(origin + "/" + spot); makeSure(web, 1); } });
    }

    /**
     * When one of the page's files got lost on the way, the page stays half empty. The page says
     * itself when it has started, so load it again when it hasn't, up to twice.
     */
    private void makeSure(WebView view, int attempt) {
        view.postDelayed(() -> {
            if (web != view || failed) return;
            view.evaluateJavascript("JSON.stringify([document.readyState, document.documentElement.outerHTML.length, "
                    + "document.documentElement.hasAttribute('data-starting'), document.body && document.body.innerText.slice(0, 400), "
                    + "performance.getEntriesByType('resource').map(e => e.name.split('/').pop() + ' ' + Math.round(e.startTime) + '-' + Math.round(e.responseEnd))])",
                    seen -> Log.w("AIFactory", "look " + attempt + ": " + seen));
            view.evaluateJavascript("!document.body || document.documentElement.hasAttribute('data-starting')", stuck -> {
                if (web != view || failed || !"true".equals(stuck)) return;
                if (attempt > 2) { showOffline(R.string.offline_text); return; }
                Log.w("AIFactory", "The page didn't start, so it is loaded again");
                view.reload();
                makeSure(view, attempt + 1);
            });
        }, 10_000L * attempt);
    }

    @SuppressLint("SetJavaScriptEnabled") // the page is the factory's own, from the paired computer only
    private void makeWeb() {
        web = new WebView(this);
        web.setBackgroundColor(getColor(R.color.sky));
        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true); // remembers light or dark
        settings.setAllowFileAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setGeolocationEnabled(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.addJavascriptInterface(new Bridge(), "FactoryApp");
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Files());
        web.setDownloadListener((url, agent, disposition, type, length) -> saveFile(url, disposition));
        webBox.addView(web, new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    private void closeWeb() {
        closeTunnel();
        if (web == null) return;
        webBox.removeView(web);
        web.destroy();
        web = null;
    }

    private void show(View wanted) {
        for (View view : new View[] {webBox, startingView, pairView, offlineView}) {
            view.setVisibility(view == wanted ? View.VISIBLE : View.GONE);
        }
        if (wanted != webBox) endSplash(); // the page itself says when it is ready
    }

    private void showOffline(int words) {
        failed = true;
        if (!onComputer) {
            findViewById(R.id.starting_wheel).setVisibility(View.GONE);
            ((TextView) findViewById(R.id.starting_text)).setText(R.string.start_failed);
            show(startingView);
            return;
        }
        ((TextView) findViewById(R.id.offline_text)).setText(words);
        show(offlineView);
    }

    private boolean isFactory(Uri uri) {
        if (shownOrigin == null) return false;
        Uri home = Uri.parse(shownOrigin);
        return home.getScheme().equals(uri.getScheme()) && home.getHost().equalsIgnoreCase(uri.getHost())
                && home.getPort() == uri.getPort();
    }

    private final class Pages extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (isFactory(uri)) {
                if (!SWITCH.equals(uri.getPath())) return false;
                view.post(MainActivity.this::switchPlace);
                return true;
            }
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
            if (reply.getStatusCode() == 401 && onComputer && isFactory(request.getUrl())) {
                keep.forget();
                view.post(() -> askToPair(getString(R.string.removed)));
            } else if (request.isForMainFrame()) {
                showOffline(R.string.offline_text);
            }
        }

        @Override
        public void onPageStarted(WebView view, String url, Bitmap icon) { failed = false; }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (failed) return;
            show(webBox);
            view.postDelayed(MainActivity.this::endSplash, 1500); // for a computer with an older version
        }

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
                    .putExtra(Intent.EXTRA_MIME_TYPES, kinds(params))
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

    /** Pictures and documents for a chat, and only text for a skill. */
    private static String[] kinds(WebChromeClient.FileChooserParams params) {
        for (String type : params.getAcceptTypes()) {
            if (type.startsWith("image/")) {
                return new String[] {"image/*", "application/pdf", "text/*", "application/json",
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "application/octet-stream"};
            }
        }
        return new String[] {"text/*", "application/octet-stream"};
    }

    private void saveFile(String url, String disposition) {
        Uri uri = Uri.parse(url);
        if (!isFactory(uri)) return;
        savingPath = uri.getEncodedPath();
        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("application/octet-stream") // keeps the name's own ending, .md included
                .putExtra(Intent.EXTRA_TITLE, Pairing.fileName(disposition));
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
            Engine.Door door = onComputer ? null : Engine.door();
            String path = savingPath, origin = keep.origin(), token = keep.token(), mark = keep.fingerprint();
            savingPath = null;
            background.execute(() -> {
                boolean saved = false;
                try (OutputStream out = getContentResolver().openOutputStream(target, "wt")) {
                    if (out != null && door != null) {
                        Pinned.downloadLocal(door.origin + path, LOCAL_COOKIE + "=" + door.secret, out, MOST_BYTES);
                        saved = true;
                    } else if (out != null && token != null) {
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
    protected void onPause() {
        if (!onComputer) WorkService.startIfBusy(this);
        super.onPause();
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
        if (web == null || webBox.getVisibility() != View.VISIBLE) { moveTaskToBack(true); return; }
        // First close what is open on the page: a list, a menu or the settings.
        web.evaluateJavascript("Boolean(window.factoryBack && factoryBack())", closed -> {
            if (web == null || "true".equals(closed)) return;
            if (web.canGoBack()) web.goBack();
            else moveTaskToBack(true);
        });
    }

    @Override
    @SuppressWarnings("deprecation") // for Android 12 and older
    public void onBackPressed() { goBack(); }
}
