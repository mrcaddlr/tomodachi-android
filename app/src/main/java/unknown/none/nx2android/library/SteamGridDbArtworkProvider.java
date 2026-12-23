package unknown.none.nx2android.library;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/** Optional SteamGridDB artwork provider. It never logs or exposes the user's API key. */
public final class SteamGridDbArtworkProvider implements ArtworkManager.ArtworkProvider {
    private static final String API = "https://www.steamgriddb.com/api/v2";
    private final Context context;

    public SteamGridDbArtworkProvider(Context context) {
        this.context = context.getApplicationContext();
    }

    public static boolean testKey(String key) throws IOException {
        if (key == null || key.trim().isEmpty()) return false;
        JSONObject response = apiJson("/search/autocomplete/" + encode("Portal 2"), key.trim());
        return response.optBoolean("success", false);
    }

    @Override public byte[] find(String title, String packageName) throws IOException {
        String key = SecureSteamGridDBKey.read(context);
        if (key.isEmpty() || title == null || title.trim().isEmpty()) return null;

        JSONObject search = apiJson("/search/autocomplete/" + encode(title.trim()), key);
        JSONArray games = search.optJSONArray("data");
        if (games == null || games.length() == 0) return null;

        String wanted = normalize(title);
        JSONObject match = null;
        for (int i = 0; i < games.length(); i++) {
            JSONObject candidate = games.optJSONObject(i);
            if (candidate != null && wanted.equals(normalize(candidate.optString("name", "")))) {
                match = candidate;
                break;
            }
        }
        if (match == null) return null;

        String id = match.optString("id", "");
        if (id.isEmpty()) return null;
        JSONObject grids = apiJson("/grids/game/" + id
                + "?dimensions=600x900&types=static&nsfw=false&humor=false&epilepsy=false", key);
        JSONArray results = grids.optJSONArray("data");
        if (results == null || results.length() == 0) return null;
        JSONObject first = results.optJSONObject(0);
        if (first == null) return null;
        String imageUrl = first.optString("thumb", first.optString("url", ""));
        if (imageUrl.isEmpty()) return null;
        return download(imageUrl);
    }

    private static JSONObject apiJson(String path, String key) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(API + path).openConnection();
        connection.setRequestMethod("GET");
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(15000);
        connection.setRequestProperty("Authorization", "Bearer " + key);
        connection.setRequestProperty("Accept", "application/json");
        try {
            int status = connection.getResponseCode();
            InputStream stream = status >= 200 && status < 300
                    ? connection.getInputStream() : connection.getErrorStream();
            String body = readText(stream, 1024 * 1024);
            if (status == 401) throw new IOException("SteamGridDB rejected the API key. Check it in Settings.");
            if (status < 200 || status >= 300) throw new IOException("SteamGridDB request failed (HTTP " + status + ").");
            JSONObject json = new JSONObject(body);
            if (!json.optBoolean("success", false)) throw new IOException("SteamGridDB returned an unsuccessful response.");
            return json;
        } catch (org.json.JSONException e) {
            throw new IOException("SteamGridDB returned an invalid response.", e);
        } finally {
            connection.disconnect();
        }
    }

    private static byte[] download(String address) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setConnectTimeout(10000);
        connection.setReadTimeout(20000);
        try (InputStream in = connection.getInputStream();
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16384];
            int count;
            int total = 0;
            while ((count = in.read(buffer)) != -1) {
                total += count;
                if (total > 8 * 1024 * 1024) throw new IOException("Artwork image is too large.");
                out.write(buffer, 0, count);
            }
            return out.toByteArray();
        } finally {
            connection.disconnect();
        }
    }

    private static String readText(InputStream stream, int limit) throws IOException {
        if (stream == null) return "";
        try (InputStream in = stream; ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            int total = 0;
            while ((count = in.read(buffer)) != -1) {
                total += count;
                if (total > limit) throw new IOException("SteamGridDB response was too large.");
                out.write(buffer, 0, count);
            }
            return out.toString(StandardCharsets.UTF_8.name());
        }
    }

    private static String encode(String value) throws IOException {
        return URLEncoder.encode(value, StandardCharsets.UTF_8.name()).replace("+", "%20");
    }

    private static String normalize(String value) {
        return value == null ? "" : value.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]", "");
    }
}
