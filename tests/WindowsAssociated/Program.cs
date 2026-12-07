using Microsoft.Web.WebView2.WinForms;
using System.Diagnostics;
using System.Reflection;
using System.Text.Json;
using System.Text.RegularExpressions;

// Standalone test host, NOT part of the published client. It runs the exact
// published ClientWindow on a real WebView2, with no debugging port or trust bypass.
internal static class Program
{
    static void Require(bool condition, string message)
    {
        if (!condition) throw new InvalidOperationException(message);
    }

    [STAThread]
    static int Main(string[] args)
    {
        Require(Environment.GetEnvironmentVariable("GITHUB_ACTIONS") == "true" &&
                Environment.GetEnvironmentVariable("RUNNER_ENVIRONMENT") == "github-hosted" &&
                Environment.GetEnvironmentVariable("RUNNER_OS") == "Windows", "Disposable hosted Windows runner required");
        Require(args.Length == 2, "Fixture and phase required");
        string fixturePath = Path.GetFullPath(args[0]);
        string temp = Path.GetFullPath(Environment.GetEnvironmentVariable("RUNNER_TEMP")!);
        Require(fixturePath.StartsWith(temp + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase), "Fixture outside runner temp");
        using var fixture = JsonDocument.Parse(File.ReadAllText(fixturePath));
        var f = fixture.RootElement;
        string requestedPhase = args[1];
        bool legacy = requestedPhase is "legacyAssociate" or "legacyOffline";
        bool migration = requestedPhase == "migrate";
        string phase = requestedPhase switch { "legacyAssociate" => "associate", "legacyOffline" => "offline", "migrate" => "persist", _ => requestedPhase };
        string origin = f.GetProperty("origin").GetString()!, token = f.GetProperty("token").GetString()!;
        Require(Regex.IsMatch(origin, @"\Ahttps://127\.0\.0\.1:[0-9]{1,5}\z") && Regex.IsMatch(token, @"\A[A-Za-z0-9_-]{43}\z"), "Unexpected synthetic origin or token");
        long uid = f.GetProperty("uid").GetInt64(), occurrence = f.GetProperty("occurrence").GetInt64();
        string operation = Path.Combine(Path.GetDirectoryName(fixturePath)!, "operation.json");
        string undoOperation = Path.Combine(Path.GetDirectoryName(fixturePath)!, "undo.json");
        string profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KidOnTrack", "Client");
        Require(string.Equals(Path.GetFullPath(profile), f.GetProperty("profile").GetString(), StringComparison.OrdinalIgnoreCase), "Unexpected OS client profile path");
        bool initial = phase is "associate" or "parentAssociate";
        string profileMarker = Path.Combine(profile, "native-shell-v1");
        Require(initial ? !Directory.Exists(profile) : (legacy || migration) ? Directory.Exists(Path.Combine(profile, "WebView")) && !File.Exists(profileMarker) : File.Exists(profileMarker), "Unexpected native profile state");
        using var mutex = new Mutex(true, @"Local\KidOnTrack.Client", out bool first);
        Require(first, "Existing native client process");
        ApplicationConfiguration.Initialize();
        var assembly = Assembly.LoadFrom(Path.Combine(AppContext.BaseDirectory, "KidOnTrack.Client.dll"));
        using var window = (Form)Activator.CreateInstance(assembly.GetType("ClientWindow", throwOnError: true)!, nonPublic: true)!;
        var view = window.Controls.OfType<WebView2>().Single();
        string signed = (legacy ? "window.__kotNativeVerifiedShell!==true&&window.__kotWindowsBackup!==true" : "window.__kotNativeVerifiedShell===true&&window.__kotWindowsBackup===true") + "&&location.origin===" + JsonSerializer.Serialize(origin);
        string account = signed + "&&me?.id===" + uid;
        string saved = "OfflineWindow.get()", op = saved + ".queue[0]";
        string off = $"document.querySelector('[data-off-window=\"{occurrence}\"]')";
        string online = $"document.querySelector('[data-action=toggle][data-id=\"{occurrence}\"]')";
        async Task<string> Evaluate(string script) => await view.CoreWebView2.ExecuteScriptAsync(script).WaitAsync(TimeSpan.FromSeconds(5));
        async Task<bool> Is(string expression) => await Evaluate("(()=>{try{return !!(" + expression + ")}catch(e){return false}})()") == "true";
        var parent = new ParentLifecycle(f, signed, account, Is, Evaluate);
        var elapsed = Stopwatch.StartNew();
        using var timer = new System.Windows.Forms.Timer { Interval = 250 };
        bool busy = false, submittedAddress = false, submittedPair = false, clicked = false, passed = false;
        uint browserPid = 0;
        string stage = "initialize WebView2";
        timer.Tick += async (_, _) =>
        {
            if (busy) return;
            busy = true;
            try
            {
                Require(elapsed.Elapsed < TimeSpan.FromSeconds(120), "Native phase timed out");
                if (initial && !submittedAddress)
                {
                    stage = "native connection dialog";
                    var dialog = Application.OpenForms.Cast<Form>().SingleOrDefault(w => w != window && w.Visible);
                    if (dialog is null) return;
                    var box = dialog.Controls.OfType<TextBox>().Single();
                    Require(dialog.AcceptButton is Button, "Connection dialog unavailable");
                    box.Text = origin + "/#pair=" + token;
                    submittedAddress = true;
                    ((Button)dialog.AcceptButton!).PerformClick();
                    return;
                }
                if (view.CoreWebView2 is null) return;
                browserPid = view.CoreWebView2.BrowserProcessId;
                if (initial)
                {
                    stage = legacy ? "legacy invitation form" : "signed invitation form";
                    if (!submittedPair)
                    {
                        if (!await Is(signed + "&&document.querySelector('#pair-token')?.value===" + JsonSerializer.Serialize(token))) return;
                        Require(await Evaluate("(()=>{document.querySelector('#pair-form button').click();return true})()") == "true", "Pair action failed");
                        submittedPair = true;
                    }
                    stage = "associated 30-day window";
                    if (phase == "parentAssociate")
                    {
                        if (!await Is(parent.ParentStored + "&&!offlineMode&&AdminConnection.current()") || !await parent.Ack()) return;
                    }
                    else
                    {
                        if (!await Is(account + "&&paired===true&&!offlineMode&&" + online + "?.getAttribute('aria-pressed')==='false'&&" +
                            saved + "?.window.tasks.length===30&&" + saved + ".window.tasks.every(t=>t.title==='Q2 routine')&&" +
                            saved + ".queue.length===0&&OfflineWindow.fresh(" + saved + ".window)")) return;
                        stage = "server acknowledged the committed window";
                        if (!await Is("window.__kotQ2AckProbe===true"))
                        {
                            await Evaluate("(()=>{if(!window.__kotQ2AckInFlight){window.__kotQ2AckInFlight=true;api('/offline/v1/status').then(v=>{window.__kotQ2AckProbe=!!v.synced_at}).catch(()=>{}).finally(()=>{window.__kotQ2AckInFlight=false})}return true})()");
                            return;
                        }
                    }
                }
                else if (phase == "offline")
                {
                    stage = "offline task in cold-start WebView2";
                    if (!clicked)
                    {
                        if (!await Is(account + "&&offlineMode&&" + saved + "?.paired===true&&" + off + "&&!" + off + ".checked&&!" + off + ".disabled")) return;
                        Require(await Evaluate("(()=>{" + off + ".click();return true})()") == "true", "Offline action failed");
                        clicked = true;
                    }
                    stage = "offline queue persisted";
                    if (!await Is(saved + "?.queue.length===1&&" + op + ".occurrence===" + occurrence + "&&" + off + "?.checked===true")) return;
                    string id = await Evaluate(op + ".id");
                    Require(Regex.IsMatch(id, "^\"[A-Za-z0-9_-]{16,128}\"$"), "Invalid operation ID");
                    File.WriteAllText(operation, id);
                }
                else if (phase == "persist")
                {
                    stage = "same queued operation after process exit";
                    string expected = File.ReadAllText(operation);
                    Require(Regex.IsMatch(expected, "^\"[A-Za-z0-9_-]{16,128}\"$"), "Invalid fixture operation ID");
                    if (!await Is(account + "&&offlineMode&&" + saved + "?.paired===true&&" + saved + "?.queue.length===1&&" +
                        op + ".id===" + expected + "&&" + op + ".occurrence===" + occurrence + "&&" + off + "?.checked===true")) return;
                }
                else if (phase == "reconnect")
                {
                    stage = "automatic sync and refreshed account";
                    if (!await Is(account + "&&paired===true&&!offlineMode&&" + saved + "?.queue.length===0&&!" + saved + ".needsRefresh&&" + saved + ".window.tasks.some(t=>t.id===" + occurrence + "&&t.completed_at&&t.undo_grant)&&" + online + "?.getAttribute('aria-pressed')==='true'")) return;
                }
                else if (phase is "pendingUndo" or "persistUndo")
                {
                    stage = "offline undo awaiting revocation";
                    if (phase == "pendingUndo" && !clicked)
                    {
                        if (!await Is(account + "&&offlineMode&&" + saved + "?.queue.length===0&&" + off + "?.checked===true&&!" + off + ".disabled")) return;
                        Require(await Evaluate("(()=>{" + off + ".click();return true})()") == "true", "Offline undo failed");
                        clicked = true;
                    }
                    if (!await Is(account + "&&offlineMode&&" + saved + "?.queue.length===1&&" + op + ".undo===true&&" + op + ".occurrence===" + occurrence + "&&" + off + "?.checked===false")) return;
                    string id = await Evaluate(op + ".id");
                    Require(Regex.IsMatch(id, "^\"[A-Za-z0-9_-]{16,128}\"$") && id != File.ReadAllText(operation), "Invalid undo ID");
                    if (phase == "pendingUndo") File.WriteAllText(undoOperation, id);
                    else Require(id == File.ReadAllText(undoOperation), "Undo ID changed after restart");
                }
                else if (phase is "revoked" or "revokedOffline")
                {
                    stage = "revoked account inaccessible";
                    if (!await Is(signed + "&&document.querySelector('#login')&&me===null&&OfflineWindow.isLocked()&&!OfflineWindow.get()&&!document.querySelector('[data-off-window]')")) return;
                }
                else if (phase is "parentOffline" or "parentPersist" or "parentReconnect" or "parentSwitch" or "switchedOffline")
                {
                    try { if (!await parent.Step(phase)) return; }
                    finally { stage = parent.Stage; }
                }
                else throw new InvalidOperationException("Unknown native phase");
                if (legacy || migration)
                {
                    stage = "real service worker and executable cache migration";
                    if (!await Is("window.__kotQ2LegacyCacheProbe===true"))
                    {
                        await Evaluate("(()=>{if(!window.__kotQ2LegacyCacheInFlight){window.__kotQ2LegacyCacheInFlight=true;Promise.all([navigator.serviceWorker.getRegistrations(),caches.keys()]).then(([r,k])=>{const shell=k.some(n=>/^kidontrack-shell-[a-f0-9]{64}$/.test(n));window.__kotQ2LegacyCacheProbe=" +
                            (legacy ? "r.length>0&&shell&&navigator.serviceWorker.controller!==null" : "r.length===0&&!shell&&navigator.serviceWorker.controller===null") +
                            "}).catch(()=>{}).finally(()=>{window.__kotQ2LegacyCacheInFlight=false})}return true})()");
                        return;
                    }
                    if (legacy && phase == "offline")
                    {
                        string generation = await Evaluate("localStorage.getItem('kot-offline-generation')");
                        Require(Regex.IsMatch(generation, "^\"[A-Za-z0-9_-]{16,128}\"$"), "Invalid legacy generation");
                        File.WriteAllText(Path.Combine(Path.GetDirectoryName(fixturePath)!, "legacy-generation.json"), generation);
                    }
                    if (migration)
                    {
                        string generation = File.ReadAllText(Path.Combine(Path.GetDirectoryName(fixturePath)!, "legacy-generation.json"));
                        Require(await Evaluate("localStorage.getItem('kot-offline-generation')") == generation, "Legacy generation changed during migration");
                    }
                }
                Require(browserPid != 0 && (legacy ? !File.Exists(profileMarker) : File.ReadAllBytes(profileMarker).SequenceEqual(new byte[] { 1 })), "Native profile marker or browser process absent");
                passed = true;
                timer.Stop(); window.Close();
            }
            catch (Exception error)
            {
                // No raw exception/DOM/credential dump in public CI.
                Console.Error.WriteLine($"Windows associated phase failed: {requestedPhase}; stage={stage}; {error.GetType().Name}");
                timer.Stop();
                foreach (Form dialog in Application.OpenForms.Cast<Form>().Where(w => w != window).ToArray()) dialog.Close();
                window.Close();
            }
            finally { busy = false; }
        };
        timer.Start();
        Application.Run(window);
        if (!passed) return 1;
        Console.WriteLine($"Windows associated phase passed: {requestedPhase}; browser={browserPid}");
        return 0;
    }
}
