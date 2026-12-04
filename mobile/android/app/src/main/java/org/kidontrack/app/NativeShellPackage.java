package org.kidontrack.app;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;

/** Bounded copy from the app's packaged resources into a new private stage. */
final class NativeShellPackage {
    private static final int LIMIT=8*1024*1024, META=512*1024;
    interface Source {
        String[] list(String directory)throws IOException;
        InputStream open(String name)throws IOException;
    }
    private static IOException invalid(){return new IOException("Invalid bundled shell package");}
    private static int copy(Source source,String name,Path destination,int limit)throws IOException{
        try(InputStream input=source.open(name);OutputStream out=Files.newOutputStream(destination,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE)){
            if(input==null)throw invalid();
            byte[] buffer=new byte[8192];int total=0;
            for(int n;(n=input.read(buffer))!=-1;){
                if(n<=0||n>limit-total)throw invalid();
                out.write(buffer,0,n);total+=n;
            }
            return total;
        }
    }
    static void stage(Source source,Path destination)throws IOException{
        String[] top=source.list("");
        if(top==null||top.length!=3||!new HashSet<>(Arrays.asList(top)).equals(new HashSet<>(Arrays.asList("manifest.kot","worker.js","assets"))))throw invalid();
        String[] names=source.list("assets");
        if(names==null||names.length<1||names.length>256)throw invalid();
        Set<String> seen=new HashSet<>();
        for(String name:names)if(name==null||!name.matches("[a-f0-9]{64}")||!seen.add(name))throw invalid();
        Path assets=Files.createDirectory(destination.resolve("assets"));
        copy(source,"manifest.kot",destination.resolve("manifest.kot"),META);
        copy(source,"worker.js",destination.resolve("worker.js"),LIMIT);
        int total=0;
        for(String name:names)total+=copy(source,"assets/"+name,assets.resolve(name),LIMIT-total);
        // Signature and complete inventory are independently verified by the
        // existing VerifiedShellStore before installation and selection.
    }
}
