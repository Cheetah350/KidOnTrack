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
