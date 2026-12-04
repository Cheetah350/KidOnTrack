import org.kidontrack.app.VerifiedShellStore;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HexFormat;

/** Runs on the release-tree export, never a production signing key. */
public class ActualShellContracts {
    public static void main(String[] args)throws Exception{
        Path root=Path.of(args[0]),candidate=Path.of(args[1]);
        byte[] key=HexFormat.of().parseHex(args[2]);String pin=args[3],bundle=args[4];
        VerifiedShellStore store=new VerifiedShellStore(root);
        String generation=store.install(candidate,key,pin,bundle);
        store.select(generation,key,pin,bundle);
        VerifiedShellStore.LoadedShell loaded=new VerifiedShellStore(root).load(key,pin,bundle);
        if(!bundle.equals(loaded.bundleId()))throw new AssertionError("release bundle mismatch");
        var rows=Files.readAllLines(candidate.resolve("manifest.kot"),StandardCharsets.US_ASCII);
        int count=Integer.parseInt(rows.get(5));
        for(int i=6;i<6+count;i++){
            String[] fields=rows.get(i).split(" ",3);
            String url=fields[2];byte[] actual=loaded.readAsset(url);
            String digest=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(actual));
            if(actual.length!=Integer.parseInt(fields[0])||!digest.equals(fields[1]))
                throw new AssertionError("release resource mismatch: "+url);
        }
        if(!Arrays.equals(loaded.readWorker(),Files.readAllBytes(candidate.resolve("worker.js"))))
            throw new AssertionError("release worker mismatch");
        System.out.println("Verified signed release-tree package: "+count+" assets and worker PASS");
    }
}
