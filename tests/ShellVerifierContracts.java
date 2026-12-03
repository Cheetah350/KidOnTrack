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
    public static void main(String[] args){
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
        System.out.println("Shell verifier: 18 contracts PASS (including no platform Ed25519)");
    }
}
