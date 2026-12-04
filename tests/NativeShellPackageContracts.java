package org.kidontrack.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;

public class NativeShellPackageContracts {
    static final String A="a".repeat(64),B="b".repeat(64);
    static final int LIMIT=8*1024*1024;
    static int count;
    static class Fixture implements NativeShellPackage.Source {
        String[] top={"manifest.kot","worker.js","assets"},names={A,B};
        Map<String,byte[]> files=new HashMap<>(Map.of("manifest.kot",new byte[]{1},"worker.js",new byte[]{2},"assets/"+A,new byte[]{3},"assets/"+B,new byte[]{4}));
        public String[] list(String dir){return dir.isEmpty()?top:names;}
        public InputStream open(String name)throws IOException{if(!files.containsKey(name))throw new IOException("missing");return new ByteArrayInputStream(files.get(name));}
    }
    static void run(Fixture f,boolean success)throws IOException{
        Path stage=Files.createTempDirectory("kot-bundled-contract-");
        try {
            boolean ok=true;
            try{NativeShellPackage.stage(f,stage);}catch(IOException rejected){ok=false;}
            if(ok!=success)throw new AssertionError("unexpected stage result");
            if(ok)for(String name:f.files.keySet())if(!Arrays.equals(Files.readAllBytes(stage.resolve(name)),f.files.get(name)))throw new AssertionError("copy mismatch");
            count++;
        }finally{try(var files=Files.walk(stage)){for(Path p:files.sorted(Comparator.reverseOrder()).toList())Files.delete(p);}}
    }
    public static void main(String[] args)throws Exception{
        run(new Fixture(),true);
        Fixture f=new Fixture();f.top=new String[]{"manifest.kot","worker.js","assets","other"};run(f,false);
        f=new Fixture();f.top=new String[]{"manifest.kot","worker.js","worker.js"};run(f,false);
        f=new Fixture();f.names=new String[]{A,A};run(f,false);
        f=new Fixture();f.names=new String[]{"../escape"};run(f,false);
        f=new Fixture();f.names=new String[257];run(f,false);
        f=new Fixture();f.files.remove("worker.js");run(f,false);
        f=new Fixture();f.files.put("manifest.kot",new byte[512*1024+1]);run(f,false);
        f=new Fixture();f.files.put("worker.js",new byte[LIMIT+1]);run(f,false);
        f=new Fixture();f.files.put("assets/"+A,new byte[LIMIT]);run(f,false);
        f=new Fixture();f.files.put("assets/"+A,new byte[LIMIT-1]);run(f,true);
        System.out.println("Native bundled shell staging contracts: "+count+" PASS");
    }
}
