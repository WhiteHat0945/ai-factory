package app.aifactory.phone;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Remembers the paired computer. The token is encrypted with a key that never leaves the phone. */
final class Keep {
    private static final String KEY = "factory-token";
    private final SharedPreferences saved;

    Keep(Context context) {
        saved = context.getSharedPreferences("computer", Context.MODE_PRIVATE);
    }

    /** Whether the person chose to use a computer. Phones paired before there was a choice did. */
    boolean usesComputer() { return saved.getBoolean("computer", saved.contains("token")); }
    void useComputer(boolean yes) { saved.edit().putBoolean("computer", yes).apply(); }

    /** "light" or "dark" when the person chose one, or "" to go by the phone's own setting. */
    String look() { return saved.getString("look", ""); }
    void look(String chosen) { saved.edit().putString("look", chosen).apply(); }

    String origin() { return saved.getString("origin", null); }
    String fingerprint() { return saved.getString("fingerprint", null); }

    void save(String origin, String fingerprint, String token) throws GeneralSecurityException {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key());
        byte[] hidden = cipher.doFinal(token.getBytes(StandardCharsets.UTF_8));
        byte[] iv = cipher.getIV();
        byte[] all = Arrays.copyOf(iv, iv.length + hidden.length);
        System.arraycopy(hidden, 0, all, iv.length, hidden.length);
        saved.edit().putString("origin", origin).putString("fingerprint", fingerprint)
                .putInt("iv", iv.length).putString("token", Base64.encodeToString(all, Base64.NO_WRAP)).apply();
    }

    /** The token, or null when this phone isn't paired or the key is gone. */
    String token() {
        String text = saved.getString("token", null);
        if (text == null || origin() == null || fingerprint() == null) return null;
        try {
            byte[] all = Base64.decode(text, Base64.NO_WRAP);
            int size = saved.getInt("iv", 12);
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, all, 0, size));
            return new String(cipher.doFinal(all, size, all.length - size), StandardCharsets.UTF_8);
        } catch (GeneralSecurityException | IllegalArgumentException e) {
            return null;
        }
    }

    void forget() {
        // The address stays, because it is usually typed again right away.
        saved.edit().remove("token").remove("iv").remove("fingerprint").apply();
    }

    private static SecretKey key() throws GeneralSecurityException {
        try {
            KeyStore store = KeyStore.getInstance("AndroidKeyStore");
            store.load(null);
            SecretKey found = (SecretKey) store.getKey(KEY, null);
            if (found != null) return found;
            KeyGenerator maker = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
            maker.init(new KeyGenParameterSpec.Builder(KEY, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                    .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                    .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
            return maker.generateKey();
        } catch (java.io.IOException e) {
            throw new GeneralSecurityException(e);
        }
    }
}
