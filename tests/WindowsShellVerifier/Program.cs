using System.Text;
using KidOnTrack.Verification;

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
Require(!Check(assets,new(files){["/"]="hack"},signature,bundle),"changed root");
Require(!Check(assets,new(files){["/sw.js"]="worker!\n"},signature,bundle),"changed worker");
Require(!Check(assets,new(files){["/static/app.js?v=1"]="scriptx"},signature,bundle),"oversize");
var missing=new Dictionary<string,string>(files); missing.Remove("/static/app.js?v=1");
Require(!Check(assets,missing,signature,bundle),"missing");
Require(!Check(assets.Reverse().ToArray(),files,signature,bundle),"order");
Require(!Check([assets[0],assets[0]],files,signature,bundle),"duplicate");
Require(!Check(assets,files,"A"+signature[1..],bundle),"signature");
Require(!Check(assets,files,signature,new string('0',64)),"pin");
Console.WriteLine("Windows shell signature contracts: PASS");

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
    }
    Console.WriteLine("Windows shell store contracts: PASS");
}
finally { Directory.Delete(work,recursive:true); }
