package app.aifactory.phone;

import android.app.ActivityManager;
import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import com.chaquo.python.PyException;
import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;
import org.json.JSONObject;

/** The factory inside this app: the same Python program as on a computer, and Ollama beside it. */
final class Engine {
    /** Where the factory answers, and the secret that lets only this app in. */
    static final class Door {
        final String origin;
        final String secret;
        Door(String origin, String secret) { this.origin = origin; this.secret = secret; }
    }

    interface Ready { void with(Door door); }

    private static final ExecutorService STARTER = Executors.newSingleThreadExecutor();
    private static volatile PyObject factory;
    private static volatile Door door;

    private Engine() {}

    static Door door() { return door; }

    /** Start it once, and say when it answers. `then` gets null when it couldn't start. */
    static void start(Context context, Ready then) {
        Context app = context.getApplicationContext();
        STARTER.execute(() -> {
            if (door == null) {
                try {
                    if (!Python.isStarted()) Python.start(new AndroidPlatform(app));
                    ActivityManager.MemoryInfo memory = new ActivityManager.MemoryInfo();
                    app.getSystemService(ActivityManager.class).getMemoryInfo(memory);
                    PyObject found = Python.getInstance().getModule("backend.on_phone");
                    JSONObject where = new JSONObject(found.callAttr("start", app.getFilesDir().getPath(),
                            app.getApplicationInfo().nativeLibraryDir, memory.totalMem).toString());
                    door = new Door("http://127.0.0.1:" + where.getInt("port"), where.getString("secret"));
                    factory = found;
                } catch (PyException | JSONException | IllegalStateException e) {
                    Log.e("AI Factory", "The factory didn't start", e);
                }
            }
            new Handler(Looper.getMainLooper()).post(() -> then.with(door));
        });
    }

    /** Whether an answer or a download is under way. */
    static boolean busy() {
        PyObject running = factory;
        try {
            return running != null && running.callAttr("busy").toBoolean();
        } catch (PyException e) {
            return false;
        }
    }
}
