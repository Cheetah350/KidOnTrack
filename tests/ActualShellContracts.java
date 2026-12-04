package org.kidontrack.app;
import java.io.IOException;
import java.io.InputStream;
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
        NativeShellPackage.Source source=new NativeShellPackage.Source(){
            public String[] list(String dir)throws IOException{
                try(var entries=Files.list(candidate.resolve(dir))){return entries.map(p->p.getFileName().toString()).toArray(String[]::new);}
            }
            public InputStream open(String name)throws IOException{return Files.newInputStream(candidate.resolve(name));}
        };
        Path cache=root.getParent();
        Path queue=cache.resolve("queue-fixture");Files.writeString(queue,"pending-operation");
        VerifiedShellStore.LoadedShell loaded=NativeShellBootstrap.open(root,cache,source,key,pin,bundle);
        NativeShellPackage.Source unavailable=new NativeShellPackage.Source(){
            public String[] list(String dir)throws IOException{throw new IOException("packaged source not needed");}
            public InputStream open(String name)throws IOException{throw new IOException("packaged source not needed");}
        };
        loaded=NativeShellBootstrap.open(root,cache,unavailable,key,pin,bundle);
        Files.delete(root.resolve("active"));
        loaded=NativeShellBootstrap.open(root,cache,unavailable,key,pin,bundle);
        if(!Files.readString(queue).equals("pending-operation"))throw new AssertionError("unrelated state lost");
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
