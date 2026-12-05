using System.Text;
using KidOnTrack.Verification;

if (args.Length == 3 && args[0] == "--backup-crash-fixture")
{
    PrivateBackupContracts.CrashFixture(args[1], args[2]);
    return;
}

const string bundle = "b476e3f55362a03f42216050ee33e57cc80de6d18f889964dc79841c361955ff";
const string pin = "68d4093162490397c65df1ded11cae45a90eeff1068e506b8dad85d4791666ef";
const string worker = "2ab3fe48e0be235574537de757332090747cc0efab789600488bd65722f21486";
const string signature = "2rMraW/EWc+3Oodf9mkL0JeAjSf0jHg0/6mdDgAYdCWu1pFAVGTOoj4JAQjUJM5INPXmg/5Mj5Ez+7HEUOC8Dg==";
byte[] key = Convert.FromHexString("13d4218479fe42e673bbce485bbfcd62f5573eb9d14071372f4c1aed166cc93c");
ShellVerifier.Asset[] assets = [
    new("/",4,"4ea140588150773ce3aace786aeef7f4049ce100fa649c94fbbddb960f1da942"),
    new("/static/app.js?v=1",6,"21a0270b7f66a1e4c25933f13a1e5a1bbb4757578072930c8189131f9c6aaae1")];
var files = new Dictionary<string,string> { ["/"]="home", ["/static/app.js?v=1"]="script", ["/sw.js"]="worker\n" };
bool Check(ShellVerifier.Asset[] a, Dictionary<string,string> f, string sig, string expected) =>
    ShellVerifier.Verify(a,worker,"kidontrack-web-shell-ed25519-v1",bundle,pin,sig,key,pin,expected,
        url=>f.TryGetValue(url,out var text)?new MemoryStream(Encoding.ASCII.GetBytes(text)):throw new IOException());
void Require(bool value, string label) { if (!value) throw new Exception(label); }
Require(Check(assets,files,signature,bundle),"Python vector");
string[] ocrNames = ["tesseract.min.js", "worker.min.js", "pdf/pdf.min.mjs", "pdf/pdf.worker.min.mjs",
    "core/tesseract-core.wasm", "core/tesseract-core.wasm.js", "licenses/dependency-lock.json",
    "lang/eng.traineddata.gz", "lang/fra.traineddata.gz", "lang/nld.traineddata.gz", "lang/deu.traineddata.gz",
    "licenses/tesseract.js.txt", "licenses/tesseract.js-core.txt", "licenses/pdfjs-dist.txt",
    "licenses/@tesseract.js-data_eng.txt", "licenses/@tesseract.js-data_fra.txt", "licenses/@tesseract.js-data_nld.txt", "licenses/@tesseract.js-data_deu.txt"];
const string ocrHash = "2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824";
string ocrIndex = "KOT-OCR-INDEX-1\n18\n" + string.Concat(ocrNames.OrderBy(n => n, StringComparer.Ordinal).Select(n => $"5 {ocrHash} {n}\n"));
const string ocrTarget = NativeOcrIndex.Prefix + "worker.min.js";
byte[] OcrRead(string index, string path, string value) =>
    NativeOcrIndex.Read(Encoding.ASCII.GetBytes(index), path, _ => new MemoryStream(Encoding.ASCII.GetBytes(value)));
void RejectOcr(string index, string path = ocrTarget, string value = "hello")
{
    try { OcrRead(index, path, value); } catch (IOException) { return; }
    throw new Exception("accepted invalid OCR resource");
}
Require(Encoding.ASCII.GetString(OcrRead(ocrIndex, ocrTarget, "hello")) == "hello", "OCR verified bytes");
foreach (string value in new[] {"jello","hell","helloo"}) RejectOcr(ocrIndex, ocrTarget, value);
foreach (string path in new[] {ocrTarget+"?v=1",NativeOcrIndex.Prefix+"../worker.min.js","/static/worker.min.js",NativeOcrIndex.Prefix+"unknown.js"}) RejectOcr(ocrIndex,path);
foreach (string invalid in new[] {"KOT-OCR-INDEX-1\n0\n",ocrIndex.Replace("worker.min.js\n","unknown.js\n"),ocrIndex.Replace("5 ","05 "),
    ocrIndex.Replace("5 ","8388609 "),ocrIndex.Replace("5 ","8388608 "),ocrIndex.Replace("\n","\r\n"),ocrIndex+"\n",
    ocrIndex.Replace("\n18\n","\n17\n"),ocrIndex.Replace("tesseract.min.js\n","worker.min.js\n")}) RejectOcr(invalid);
Console.WriteLine("17 OCR index/verified byte contracts PASS");
Require(!Check(assets,new(files){["/"]="hack"},signature,bundle),"changed root");
Require(!Check(assets,new(files){["/sw.js"]="worker!\n"},signature,bundle),"changed worker");
Require(!Check(assets,new(files){["/static/app.js?v=1"]="scriptx"},signature,bundle),"oversize");
var missing=new Dictionary<string,string>(files); missing.Remove("/static/app.js?v=1");
Require(!Check(assets,missing,signature,bundle),"missing");
Require(!Check(assets.Reverse().ToArray(),files,signature,bundle),"order");
Require(!Check([assets[0],assets[0]],files,signature,bundle),"duplicate");
Require(!Check(assets,files,"A"+signature[1..],bundle),"signature");
Require(!Check(assets,files,signature,new string('0',64)),"pin");
// Public-only protocol-1 vectors: correct signature and bytes, invalid physical aliases.
const string aliasPin = "5744e7f96b1aa6d4953b66a15c188a063e3c0fa77a4321e0e954baf850e0ca50";
byte[] aliasKey = Convert.FromHexString("104e64feab450d789bd2abee41c5bd3c9512c4bbd4d7b7a2790c15fc1a0d47a5");
const string aliasManifestHash = "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a";
ShellVerifier.Asset[][] aliasInventories = [
    [assets[0], new("/static/index.html",4,assets[0].Sha256)],
    [assets[0],assets[1],new("/static/app.js?v=2",6,assets[1].Sha256)],
    [assets[0],new("/manifest.webmanifest",2,aliasManifestHash),new("/static/manifest.webmanifest",2,aliasManifestHash)]];
string[] aliasBundles = ["ad232270e13fcc8bea4592772344b995138843c7b9c3fe4bdf6dd8b63d0d1724","fcdd90582eee7a0a89ee2c5b536038932d09b2c27406e177ad744626359d0043","f06aa5ea996c8a48bdd21f2a7a6c3ad8759ff6715efa04e06c971ec69fab78a3"];
string[] aliasSignatures = ["c2t0tDBr7ozY6a2vus2TqbHDMzPahdxfmpKm5hnDpj/S59gSz93SBmkjuyrTlgPlKSZFA42zAl78eGxZFD2wAA==","NTh2jX/qg0SYVE9srURYPHTkyimUNg2bb0YS8J/VrWOFmlk6BK3Gso1s+GgnF+JRWzvNWEXCnxk+1i5ftjxBBw==","wEy48ArjIW9OsHC6SauGLEkvVnlBtd44d/QT3bD8uwhVaswhj7abebPXUdpOU2YB8j0YnrZU9x5CVbu9jP6JDw=="];
var aliasFiles = new Dictionary<string,string>(files) {
    ["/static/index.html"]="home", ["/static/app.js?v=2"]="script",
    ["/manifest.webmanifest"]="{}", ["/static/manifest.webmanifest"]="{}" };
for(int i=0;i<aliasBundles.Length;i++)
    Require(!ShellVerifier.Verify(aliasInventories[i],worker,"kidontrack-web-shell-ed25519-v1",
        aliasBundles[i],aliasPin,aliasSignatures[i],aliasKey,aliasPin,aliasBundles[i],
        url=>aliasFiles.TryGetValue(url,out var text)?new MemoryStream(Encoding.ASCII.GetBytes(text)):throw new IOException()),
        "independently signed physical alias "+i);
Console.WriteLine("Windows shell signature contracts: PASS");
var origin = new Uri("https://family.home.arpa:8443/");
void Route(string url, string method, bool document, NativeShellRoute.Kind action, string? asset=null)
{
    var route=NativeShellRoute.Decide(origin,url,method,document);
    Require(route.Action==action && route.Asset==asset,"native route: "+url);
}
string authority=origin.GetLeftPart(UriPartial.Authority);
Route(authority+"/","GET",true,NativeShellRoute.Kind.Signed,"/");
Route(authority+"/#pair=fixture","GET",true,NativeShellRoute.Kind.Signed,"/");
Route(authority+"/calendar-oauth?code=fixture&state=fixture","GET",true,NativeShellRoute.Kind.Signed,"/static/calendar-oauth.html");
Route(authority+"/static/app.js?v=1","GET",false,NativeShellRoute.Kind.Signed,"/static/app.js?v=1");
Route(authority+"/static/app.js?v=wrong","GET",false,NativeShellRoute.Kind.Signed,"/static/app.js?v=wrong");
Route(authority+"/manifest.webmanifest","GET",false,NativeShellRoute.Kind.Signed,"/manifest.webmanifest");
Route(authority+"/api/me","GET",false,NativeShellRoute.Kind.Network);
Route(authority+"/api/login","POST",false,NativeShellRoute.Kind.Network);
Route(authority+"/api/offline/v1/replay-safe-v1","POST",false,NativeShellRoute.Kind.Network);
Route(authority+"/static/vendor/tesseract/pdf/pdf.min.mjs","GET",false,NativeShellRoute.Kind.Signed,"/static/vendor/tesseract/pdf/pdf.min.mjs");
Route(authority+"/static/vendor/tesseract/tesseract.min.js","GET",false,NativeShellRoute.Kind.Signed,"/static/vendor/tesseract/tesseract.min.js");
Route(authority+"/static/vendor/tesseract/pdf/pdf.min.mjs?v=1","GET",false,NativeShellRoute.Kind.Signed,"/static/vendor/tesseract/pdf/pdf.min.mjs?v=1");
foreach(string path in new[]{"/api/../static/app.js","/api/%2e%2e/static/app.js","/api/%2fstatic/app.js","/sw.js","/web-bundle.json","/anything","/static/../api/me","/static/%2e%2e/app.js","/static//app.js","/static/app.js?","/static/app.js?v=a?b","/manifest.webmanifest?v=1","/static/vendor/tesseract/../app.js"})
    Route(authority+path,"GET",false,NativeShellRoute.Kind.Deny);
Route(authority+"/api/me","GET",true,NativeShellRoute.Kind.Deny);
Route(authority+"/static/app.js","GET",true,NativeShellRoute.Kind.Deny);
Route(authority+"/static/app.js","POST",false,NativeShellRoute.Kind.Deny);
Route(authority+"/?unknown=1","GET",true,NativeShellRoute.Kind.Deny);
foreach(string url in new[]{"http://family.home.arpa:8443/","https://family.home.arpa/","https://other.home.arpa:8443/","https://user@family.home.arpa:8443/","not a URL"})
    Route(url,"GET",false,NativeShellRoute.Kind.Deny);
Console.WriteLine("Windows signed native routing: PASS");

string HashText(string value) => Convert.ToHexString(System.Security.Cryptography.SHA256.HashData(
    Encoding.ASCII.GetBytes(value))).ToLowerInvariant();
void Reject(Action work, string label)
{
    try { work(); }
    catch (IOException) { return; }
    catch (UnauthorizedAccessException) { return; }
    throw new Exception("Accepted invalid input: " + label);
}
void Package(string directory, string id, string fingerprint, string sig, string rawWorker,
    Dictionary<string,string> content)
{
    Directory.CreateDirectory(Path.Combine(directory, "assets"));
    var rows = new List<string> { "KOT-SHELL-PACKAGE-1", id, fingerprint, sig, HashText(rawWorker),
        content.Count.ToString(System.Globalization.CultureInfo.InvariantCulture) };
    foreach (var (url,value) in content.OrderBy(x => x.Key, StringComparer.Ordinal))
    {
        File.WriteAllBytes(Path.Combine(directory, "assets", HashText(url)), Encoding.ASCII.GetBytes(value));
        rows.Add($"{value.Length} {HashText(value)} {url}");
    }
    File.WriteAllBytes(Path.Combine(directory, "worker.js"), Encoding.ASCII.GetBytes(rawWorker));
    File.WriteAllBytes(Path.Combine(directory, "manifest.kot"), Encoding.ASCII.GetBytes(string.Join("\n", rows) + "\n"));
}
// Second independently generated public-only Python protocol-1 vector.
const string nextBundle = "6d4e55d75d1ca5b411a8eba39a4c097cd497ea6e30722a86010520943c420b49";
const string nextPin = "75a46e07e7ab1c2a7c156c3a102dda7b83c33be4297b767dcde09b9157f9d6fb";
const string nextSignature = "o4F1bdQK4SA0OhLjQsYbXRih62ETbOeGbXeLsR0u3HqN38wbKjq4wzZo/bNCqR2UnNchYV+MOvFEzNndIiJ1Dw==";
var nextKey = Convert.FromHexString("21c72b43445e3cb010dfed51fe57964be5db3bea5026525a386c3fde92f6e9f2");
string work = Path.Combine(Path.GetTempPath(), "kot-shell-contract-" + Guid.NewGuid().ToString("D"));
Directory.CreateDirectory(work);
try
{
    string root = Path.Combine(work,"store"), a = Path.Combine(work,"a"), b = Path.Combine(work,"b");
    Directory.CreateDirectory(root);
    Package(a,bundle,pin,signature,"worker\n",new() { ["/"]="home", ["/static/app.js?v=1"]="script" });
    Package(b,nextBundle,nextPin,nextSignature,"worker 2\n",new() { ["/"]="next", ["/static/app.js?v=2"]="script 2" });
    var store = new VerifiedShellStore(root);
    string first = store.Install(a,key,pin,bundle);
    Reject(() => store.Load(key,pin,bundle),"install never selects");
    Require(store.LoadGeneration(first,key,pin,bundle).BundleId==bundle,"explicit inspection");
    Reject(() => store.LoadGeneration(first,nextKey,nextPin,nextBundle),"inspection wrong pins");
    Reject(() => store.Load(key,pin,bundle),"inspection never selects");
    store.Select(first,key,pin,bundle);
    var loaded = store.Load(key,pin,bundle);
    Require(loaded.BundleId == bundle && Encoding.ASCII.GetString(loaded.ReadAsset("/")) == "home","first load");
    Require(Encoding.ASCII.GetString(loaded.ReadWorker()) == "worker\n","raw worker");
    Reject(() => loaded.ReadAsset("/static/app.js?v=2"),"unsigned URL");
    Reject(() => store.Install(b,key,pin,bundle),"wrong release pins");
    Reject(() => store.Select("../bad",key,pin,bundle),"invalid generation");
    string second = store.Install(b,nextKey,nextPin,nextBundle);
    Require(store.Load(key,pin,bundle).BundleId == bundle,"staging does not change selection");
    string meta = Path.Combine(b,"manifest.kot");
    byte[] original = File.ReadAllBytes(meta);
    File.AppendAllText(meta,"extra\n");
    Reject(() => store.Install(b,nextKey,nextPin,nextBundle),"extra metadata");
    File.WriteAllBytes(meta,original);
    File.WriteAllText(Path.Combine(b,"extra"),"extra");
    Reject(() => store.Install(b,nextKey,nextPin,nextBundle),"extra package file");
    File.Delete(Path.Combine(b,"extra"));
    string rootAsset = Path.Combine(b,"assets",HashText("/"));
    File.WriteAllText(rootAsset,"hack");
    Reject(() => store.Install(b,nextKey,nextPin,nextBundle),"tampered source");
    File.WriteAllText(rootAsset,"next");
    Require(store.Load(key,pin,bundle).BundleId == bundle,"failed staging preserves active");
    store.Select(second,nextKey,nextPin,nextBundle);
    Require(new VerifiedShellStore(root).Load(nextKey,nextPin,nextBundle).BundleId == nextBundle,"persisted selection");
    Reject(() => store.Load(key,pin,bundle),"no silent rollback");
    store.Select(first,key,pin,bundle);
    Require(store.Load(key,pin,bundle).BundleId == bundle,"explicit authorized rollback");
    File.WriteAllText(Path.Combine(root,first,"worker.js"),"modified");
    Reject(() => loaded.ReadWorker(),"digest rechecked at use");
    Reject(() => store.Load(key,pin,bundle),"corrupted generation");
    Require(Directory.Exists(Path.Combine(root,second)),"previous generation retained");
    store.Select(second,nextKey,nextPin,nextBundle);
    string marker = Path.Combine(root,"active");
    File.WriteAllText(marker,second+"\nextra");
    Reject(() => store.Load(nextKey,nextPin,nextBundle),"malformed marker");
    File.Delete(marker);
    Reject(() => store.Load(nextKey,nextPin,nextBundle),"missing marker");
    Require(store.LoadGeneration(second,nextKey,nextPin,nextBundle).BundleId==nextBundle,"explicit inspection after marker loss");
    Require(store.FindVerifiedGeneration(nextKey,nextPin,nextBundle)==second,"exact generation recovery");
    Reject(() => store.FindVerifiedGeneration(nextKey,new string('0',64),nextBundle),"recovery wrong pin");
    for(int i=0;i<65;i++) File.WriteAllText(Path.Combine(root,"extra-"+i),"");
    Reject(() => store.FindVerifiedGeneration(nextKey,nextPin,nextBundle),"bounded recovery scan");
    for(int i=0;i<65;i++) File.Delete(Path.Combine(root,"extra-"+i));
    Reject(() => store.Load(nextKey,nextPin,nextBundle),"no implicit recovery");
    store.Select(second,nextKey,nextPin,nextBundle);
    Require(store.Load(nextKey,nextPin,nextBundle).BundleId == nextBundle,"explicit marker recovery");
    if (args.Contains("--reparse"))
    {
        // Requires a test account allowed to create symbolic links. Fail, do
        // not silently skip, if the requested acceptance environment cannot.
        string redirected = Path.Combine(work,"redirected");
        Directory.CreateSymbolicLink(redirected,a);
        try { Reject(() => store.Install(redirected,key,pin,bundle),"redirected candidate"); }
        finally { Directory.Delete(redirected); }
        File.Delete(rootAsset);
        string externalAsset = Path.Combine(work,"external-asset");
        File.WriteAllText(externalAsset,"next"); // same signed bytes: reject the link itself
        File.CreateSymbolicLink(rootAsset,externalAsset);
        try { Reject(() => store.Install(b,nextKey,nextPin,nextBundle),"redirected asset"); }
        finally { File.Delete(rootAsset); }
        File.Delete(marker);
        string externalMarker = Path.Combine(work,"external-marker");
        File.WriteAllText(externalMarker,second+"\n");
        File.CreateSymbolicLink(marker,externalMarker);
        try
        {
            Reject(() => store.Load(nextKey,nextPin,nextBundle),"redirected marker");
            Reject(() => store.Select(second,nextKey,nextPin,nextBundle),"redirected selection marker");
            Require(File.ReadAllText(externalMarker)==second+"\n","external marker untouched");
        }
        finally { File.Delete(marker); }
        store.Select(second,nextKey,nextPin,nextBundle);
        var afterReparse = store.Load(nextKey,nextPin,nextBundle);
        Require(afterReparse.BundleId==nextBundle && Encoding.ASCII.GetString(afterReparse.ReadAsset("/"))=="next","reparse rejection preserves verified selection and bytes");
        Console.WriteLine("Windows redirected candidate, asset and selection marker contracts: PASS");
    }
    string bootRoot=Path.Combine(work,"boot-store"),profile=Path.Combine(work,"profile");
    Directory.CreateDirectory(profile);
    Require(NativeShellBootstrap.InspectProfile(profile,true)==NativeShellBootstrap.ProfileState.MigrationRequired,"fresh profile requires cache-only transition");
    Require(!File.Exists(Path.Combine(profile,"native-shell-v1")),"no premature signed marker");
    NativeShellBootstrap.CompleteProfileMigration(profile);
    Require(NativeShellBootstrap.InspectProfile(profile,true)==NativeShellBootstrap.ProfileState.Signed,"signed profile reopens");
    Reject(()=>NativeShellBootstrap.InspectProfile(profile,false),"no downgrade to legacy profile");
    string legacy=Path.Combine(work,"legacy-profile");Directory.CreateDirectory(legacy);
    File.WriteAllText(Path.Combine(legacy,"origin.txt"),"synthetic");
    string legacyWeb=Path.Combine(legacy,"WebView");Directory.CreateDirectory(legacyWeb);
    string sentinel=Path.Combine(legacyWeb,"pending-fixture");File.WriteAllText(sentinel,"pending-operation");
    Require(NativeShellBootstrap.InspectProfile(legacy,true)==NativeShellBootstrap.ProfileState.MigrationRequired,"legacy worker profile requires transition");
    Require(!File.Exists(Path.Combine(legacy,"native-shell-v1")),"interrupted transition cannot be accepted");
    Require(NativeShellBootstrap.InspectProfile(legacy,true)==NativeShellBootstrap.ProfileState.MigrationRequired,"retry interrupted transition");
    NativeShellBootstrap.CompleteProfileMigration(legacy);
    Require(NativeShellBootstrap.InspectProfile(legacy,true)==NativeShellBootstrap.ProfileState.Signed,"completed transition");
    Require(File.ReadAllText(Path.Combine(legacy,"origin.txt"))=="synthetic"&&File.ReadAllText(sentinel)=="pending-operation","legacy settings and unrelated data preserved");
    Reject(()=>NativeShellBootstrap.InspectProfile(legacy,false),"no fallback after migration");
    string erasing=Path.Combine(work,"erasing-profile");Directory.CreateDirectory(erasing);
    File.WriteAllText(Path.Combine(erasing,"erase.pending"),"synthetic");
    Reject(()=>NativeShellBootstrap.InspectProfile(erasing,true),"interrupted explicit purge not a migration");
    Require(File.Exists(Path.Combine(erasing,"erase.pending")),"erase state preserved");
    string queue=Path.Combine(profile,"queue-fixture");File.WriteAllText(queue,"pending-operation");
    var boot=NativeShellBootstrap.Open(bootRoot,a,key,pin,bundle);
    Require(Encoding.ASCII.GetString(boot.ReadAsset("/"))=="home","native bootstrap installs bundled package");
    string bootMarker=Path.Combine(bootRoot,"active");
    string bootName=File.ReadAllText(bootMarker).TrimEnd('\n');
    string movedSource=a+"-away";Directory.Move(a,movedSource);
    try
    {
        Require(NativeShellBootstrap.Open(bootRoot,a,key,pin,bundle).BundleId==bundle,"reopen without packaged source");
        File.Delete(bootMarker);
        Require(NativeShellBootstrap.Open(bootRoot,a,key,pin,bundle).BundleId==bundle,"recover exact generation without source");
        Require(File.ReadAllText(bootMarker).TrimEnd('\n')==bootName,"recovery selects original verified generation");
    }
    finally{Directory.Move(movedSource,a);}
    File.WriteAllText(Path.Combine(bootRoot,bootName,"assets",HashText("/")),"hack");
    Require(Encoding.ASCII.GetString(NativeShellBootstrap.Open(bootRoot,a,key,pin,bundle).ReadAsset("/"))=="home","repair from bundled signed bytes");
    Require(Directory.Exists(Path.Combine(bootRoot,bootName)),"prior generation retained");
    Reject(()=>NativeShellBootstrap.Open(bootRoot,a,key,new string('0',64),bundle),"wrong independent pin");
    Require(File.ReadAllText(queue)=="pending-operation","unrelated queue state preserved");
    Console.WriteLine("Windows shell store and native bootstrap contracts: PASS");
}
finally { Directory.Delete(work,recursive:true); }

await NativeBackupContracts.Run();
if (OperatingSystem.IsWindows()) await PrivateBackupContracts.Run();

foreach (string nativeKey in NativeText.Keys)
{
    foreach (string code in new[] { "en", "fr", "nl", "de" })
        Require(!string.IsNullOrWhiteSpace(NativeText.GetFor(nativeKey, code)), "native locale entry");
    Require(NativeText.GetFor(nativeKey, "es") == NativeText.GetFor(nativeKey, "en"), "native English fallback");
}
Require(NativeText.GetFor("client_confirm_erase", "fr").Contains("non synchronisées"), "destructive warning");
Console.WriteLine("Windows native locale resources and fallback contracts: PASS");
