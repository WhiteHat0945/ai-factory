package app.aifactory.phone;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.util.Log;

/** Keeps an answer or a download going while the person uses another app, and then ends by itself. */
public final class WorkService extends Service {
    private static final String CHANNEL = "work";
    private final Handler clock = new Handler(Looper.getMainLooper());

    /** Call this while the app is still on the screen, because Android doesn't allow it later. */
    static void startIfBusy(Context context) {
        if (!Engine.busy()) return;
        try {
            context.startForegroundService(new Intent(context, WorkService.class));
        } catch (IllegalStateException e) {
            Log.w("AI Factory", "Android didn't let the work go on in the background");
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int id) {
        getSystemService(NotificationManager.class).createNotificationChannel(new NotificationChannel(
                CHANNEL, getString(R.string.work_channel), NotificationManager.IMPORTANCE_LOW));
        Notification note = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.icon_small)
                .setContentTitle(getString(R.string.work_title))
                .setContentIntent(PendingIntent.getActivity(this, 0,
                        new Intent(this, MainActivity.class), PendingIntent.FLAG_IMMUTABLE))
                .setOngoing(true).build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(1, note, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(1, note);
        }
        clock.removeCallbacksAndMessages(null);
        clock.postDelayed(this::endWhenDone, 3000);
        return START_NOT_STICKY;
    }

    private void endWhenDone() {
        if (Engine.busy()) clock.postDelayed(this::endWhenDone, 3000);
        else stopSelf();
    }

    /** Android gives this kind of work a few hours a day. */
    @Override
    public void onTimeout(int id, int type) { stopSelf(); }

    @Override
    public void onDestroy() { clock.removeCallbacksAndMessages(null); }

    @Override
    public IBinder onBind(Intent intent) { return null; }
}
