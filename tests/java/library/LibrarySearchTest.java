package unknown.none.nx2android.library;

public final class LibrarySearchTest {
    private static int failures;
    private static void check(String name, boolean actual, boolean expected) {
        boolean ok = actual == expected;
        System.out.println((ok ? "PASS " : "FAIL ") + name);
        if (!ok) failures++;
    }

    public static void main(String[] args) {
        check("title search ignores case", LibrarySearch.matches("The Legend of Zelda", "com.game.zelda", "ZELDA"), true);
        check("package name is searchable", LibrarySearch.matches("Some Game", "com.example.mario", "example mario"), true);
        check("all query words must match", LibrarySearch.matches("Mario Kart", "com.example.racing", "mario zelda"), false);
        check("accented titles normalize", LibrarySearch.matches("Pokémon Legends", "com.game", "pokemon"), true);
        check("empty query returns all games", LibrarySearch.matches("Game", "com.game", "  "), true);
        check("null fields are safe", LibrarySearch.matches(null, null, "game"), false);
        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILED");
        if (failures != 0) System.exit(1);
    }
}
