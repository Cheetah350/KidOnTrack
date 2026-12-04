import org.kidontrack.app.ShellVerifier;
import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;

public class ShellVerifierContracts {
    // Synthetic public-only vector generated with Python cryptography using protocol 1.
    private static final String BUNDLE="b476e3f55362a03f42216050ee33e57cc80de6d18f889964dc79841c361955ff";
    private static final String KEY="68d4093162490397c65df1ded11cae45a90eeff1068e506b8dad85d4791666ef";
    private static final String WORKER="2ab3fe48e0be235574537de757332090747cc0efab789600488bd65722f21486";
    private static final String SIG="2rMraW/EWc+3Oodf9mkL0JeAjSf0jHg0/6mdDgAYdCWu1pFAVGTOoj4JAQjUJM5INPXmg/5Mj5Ez+7HEUOC8Dg==";
    private static final byte[] PUBLIC=java.util.HexFormat.of().parseHex("13d4218479fe42e673bbce485bbfcd62f5573eb9d14071372f4c1aed166cc93c");
    private static final List<ShellVerifier.Asset> ASSETS=Arrays.asList(
        new ShellVerifier.Asset("/",4,"4ea140588150773ce3aace786aeef7f4049ce100fa649c94fbbddb960f1da942"),
        new ShellVerifier.Asset("/static/app.js?v=1",6,"21a0270b7f66a1e4c25933f13a1e5a1bbb4757578072930c8189131f9c6aaae1"));
    private static ByteArrayInputStream data(String text){return new ByteArrayInputStream(text.getBytes(StandardCharsets.US_ASCII));}
    private static final ShellVerifier.Source GOOD=url->{
        switch(url){case "/":return data("home");case "/static/app.js?v=1":return data("script");case "/sw.js":return data("worker\n");default:throw new java.io.IOException();}
    };
    private static boolean verify(List<ShellVerifier.Asset> assets,String worker,String format,String declaredBundle,String declaredKey,String sig,byte[] key,String expectedKey,String expectedBundle,ShellVerifier.Source source){
        return ShellVerifier.verify(assets,worker,format,declaredBundle,declaredKey,sig,key,expectedKey,expectedBundle,source);
    }
    private static boolean check(List<ShellVerifier.Asset> assets,String sig,ShellVerifier.Source source){return verify(assets,WORKER,"kidontrack-web-shell-ed25519-v1",BUNDLE,KEY,sig,PUBLIC,KEY,BUNDLE,source);}
    private static void require(boolean value,String label){if(!value)throw new AssertionError(label);}
    // These are independently signed, public-only protocol-1 vectors with
    // correct bytes and pins but invalid duplicate physical paths.
    private static void rejectPhysicalAliases(){
        String pin="5744e7f96b1aa6d4953b66a15c188a063e3c0fa77a4321e0e954baf850e0ca50";
        byte[] key=java.util.HexFormat.of().parseHex("104e64feab450d789bd2abee41c5bd3c9512c4bbd4d7b7a2790c15fc1a0d47a5");
        String manifestHash="44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a";
        List<List<ShellVerifier.Asset>> inventories=List.of(
            List.of(ASSETS.get(0),new ShellVerifier.Asset("/static/index.html",4,ASSETS.get(0).sha256)),
            List.of(ASSETS.get(0),ASSETS.get(1),new ShellVerifier.Asset("/static/app.js?v=2",6,ASSETS.get(1).sha256)),
            List.of(ASSETS.get(0),new ShellVerifier.Asset("/manifest.webmanifest",2,manifestHash),new ShellVerifier.Asset("/static/manifest.webmanifest",2,manifestHash)));
        String[] bundles={"ad232270e13fcc8bea4592772344b995138843c7b9c3fe4bdf6dd8b63d0d1724","fcdd90582eee7a0a89ee2c5b536038932d09b2c27406e177ad744626359d0043","f06aa5ea996c8a48bdd21f2a7a6c3ad8759ff6715efa04e06c971ec69fab78a3"};
        String[] signatures={"c2t0tDBr7ozY6a2vus2TqbHDMzPahdxfmpKm5hnDpj/S59gSz93SBmkjuyrTlgPlKSZFA42zAl78eGxZFD2wAA==","NTh2jX/qg0SYVE9srURYPHTkyimUNg2bb0YS8J/VrWOFmlk6BK3Gso1s+GgnF+JRWzvNWEXCnxk+1i5ftjxBBw==","wEy48ArjIW9OsHC6SauGLEkvVnlBtd44d/QT3bD8uwhVaswhj7abebPXUdpOU2YB8j0YnrZU9x5CVbu9jP6JDw=="};
        ShellVerifier.Source source=url->{switch(url){
            case "/static/index.html":return data("home");
            case "/static/app.js?v=2":return data("script");
            case "/manifest.webmanifest":case "/static/manifest.webmanifest":return data("{}");
            default:return GOOD.open(url);
        }};
        int accepted=0;
        for(int i=0;i<bundles.length;i++)if(verify(inventories.get(i),WORKER,"kidontrack-web-shell-ed25519-v1",bundles[i],pin,signatures[i],key,pin,bundles[i],source))accepted++;
        require(accepted==0,"accepted "+accepted+" independently signed physical aliases");
    }
    public static void main(String[] args){
        rejectPhysicalAliases();
        require(check(ASSETS,SIG,GOOD),"Python vector");
        require(!check(ASSETS,SIG,url->url.equals("/")?data("hack"):GOOD.open(url)),"modified root");
        require(!check(ASSETS,SIG,url->url.equals("/sw.js")?data("worker!\n"):GOOD.open(url)),"modified worker");
        require(!check(ASSETS,SIG,url->url.equals("/static/app.js?v=1")?null:GOOD.open(url)),"missing asset");
        require(!check(ASSETS,SIG,url->url.equals("/")?data("home extra"):GOOD.open(url)),"oversize asset");
        require(!check(ASSETS,"A"+SIG.substring(1),GOOD),"invalid signature");
        require(!check(ASSETS,SIG.substring(1),GOOD),"invalid encoding");
        require(!check(Arrays.asList(ASSETS.get(1),ASSETS.get(0)),SIG,GOOD),"changed order");
        require(!check(Arrays.asList(ASSETS.get(0),ASSETS.get(0)),SIG,GOOD),"duplicate URL");
        require(!check(Arrays.asList(ASSETS.get(0),new ShellVerifier.Asset("/static/../secret",6,ASSETS.get(1).sha256)),SIG,GOOD),"traversal");
        require(!check(Arrays.asList(ASSETS.get(0),new ShellVerifier.Asset("/static/app.js?v=1",Long.MAX_VALUE,ASSETS.get(1).sha256)),SIG,GOOD),"inventory overflow");
        byte[] wrong=PUBLIC.clone();wrong[0]^=1;
        require(!verify(ASSETS,WORKER,"kidontrack-web-shell-ed25519-v1",BUNDLE,KEY,SIG,wrong,KEY,BUNDLE,GOOD),"wrong key");
        require(!verify(ASSETS,WORKER,"kidontrack-web-shell-ed25519-v1",BUNDLE,KEY,SIG,PUBLIC,KEY,"0".repeat(64),GOOD),"unauthorized version");
        require(!verify(ASSETS,WORKER,"other",BUNDLE,KEY,SIG,PUBLIC,KEY,BUNDLE,GOOD),"unknown format");
        require(!check(ASSETS,SIG,url->{throw new java.io.IOException();}),"unavailable source");
        // Remove the host JCA Ed25519 providers in this isolated test process.
        for (var provider : java.security.Security.getProviders()) {
            if (provider.getService("Signature","Ed25519") != null || provider.getService("KeyFactory","Ed25519") != null)
                java.security.Security.removeProvider(provider.getName());
        }
        var before=java.security.Security.getProviders();
        try { java.security.Signature.getInstance("Ed25519"); throw new AssertionError("JCA Ed25519 still available"); }
        catch (java.security.NoSuchAlgorithmException expected) { }
        require(check(ASSETS,SIG,GOOD),"valid without platform Ed25519");
        require(!check(ASSETS,"A"+SIG.substring(1),GOOD),"bad signature without platform Ed25519");
        require(Arrays.equals(before,java.security.Security.getProviders()),"no global provider mutation");
        System.out.println("Shell verifier: 21 contracts PASS (including no platform Ed25519)");
    }
}
