package org.kidontrack.app;

import java.io.IOException;
import java.nio.file.DirectoryStream;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.Iterator;
import java.util.stream.Stream;

/** The native startup path; only the identity compiled into the app is authorized. */
final class NativeShellBootstrap {
    private NativeShellBootstrap(){}
    static synchronized VerifiedShellStore.LoadedShell open(Path root,Path cache,NativeShellPackage.Source source,
            byte[] key,String pin,String bundle)throws IOException {
        if(key==null||key.length!=32||pin==null||!pin.matches("[a-f0-9]{64}")||
                bundle==null||!bundle.matches("[a-f0-9]{64}"))throw new IOException("Missing release authorization");
        // Resolve OS-managed aliases in the app-private parent, not the
        // replaceable store entry itself.
        root=root.toAbsolutePath().normalize();
        root=root.getParent().toRealPath().resolve(root.getFileName());
        Files.createDirectories(root);
        if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)||!root.equals(root.toRealPath()))
            throw new IOException("Redirected shell root");
        VerifiedShellStore store=new VerifiedShellStore(root);
        try{return store.load(key,pin,bundle);}catch(IOException rejected){/* exact recovery below */}
        String generation;
        try{generation=store.findVerifiedGeneration(key,pin,bundle);}
        catch(IOException rejected){
            // Preserve all existing generations. Refuse unbounded repair or
            // a redirected root rather than deleting any prior package.
            if(!Files.isDirectory(root,LinkOption.NOFOLLOW_LINKS)||!root.equals(root.toRealPath()))throw rejected;
            int entries=0,matching=0;
            try(DirectoryStream<Path> stream=Files.newDirectoryStream(root)){
                for(Path child:stream){
                    if(++entries>60)throw rejected;
                    if(child.getFileName().toString().startsWith(bundle+"-")&&++matching>=4)throw rejected;
                }
            }
            Path stage=Files.createTempDirectory(cache,"kot-bundled-");
            try{
                NativeShellPackage.stage(source,stage);
                generation=store.install(stage,key,pin,bundle);
            }finally{
                try(Stream<Path> paths=Files.walk(stage)){
                    Iterator<Path> reverse=paths.sorted(Comparator.reverseOrder()).iterator();
                    while(reverse.hasNext())Files.deleteIfExists(reverse.next());
                }
            }
        }
        store.select(generation,key,pin,bundle);
        return store.load(key,pin,bundle);
    }
}
