using System.Text.Json;
using System.Text.RegularExpressions;

// Synthetic fixture only. Drive actual DOM controls, not storage or sessions.
internal sealed class ParentLifecycle(JsonElement fixture, string signed, string account,
    Func<string, Task<bool>> Is, Func<string, Task<string>> Evaluate)
{
    const string Saved = "OfflineWindow.get()";
    const string Editor = "document.querySelector('#editor')";
    const string Name = "document.querySelector('#f-name')";
    const string Save = "document.querySelector('#editor button[type=submit]')";
    const string Draft = "Q2 offline draft sentinel";
    int step;
    public string Stage { get; private set; } = "parent initialization";

    public string ParentStored => account + "&&me.role==='parent'&&paired===true&&" +
        Saved + "?.user.id===me.id&&" + Saved + ".user.role==='parent'&&" +
        Saved + ".window.user_id===me.id&&" + Saved + ".window.role==='parent'&&" +
        Saved + ".window.tasks.length===60&&" + Saved + ".window.tasks.filter(t=>t.title==='Q2 routine').length===30&&" +
        Saved + ".window.tasks.filter(t=>t.title==='Other private routine').length===30&&" +
        Saved + ".window.tasks.every(t=>!t.grant&&!t.undo_grant&&!t.checklist_grant)&&" +
        Saved + ".queue.length===0&&OfflineWindow.fresh(" + Saved + ".window)";

    const string NoDraft = "!JSON.stringify(OfflineWindow.get()).includes('" + Draft + "')&&" +
        "!Object.keys(localStorage).some(k=>String(localStorage.getItem(k)).includes('" + Draft + "'))";

    async Task Click(string selector)
    {
        if (await Evaluate("(()=>{const b=document.querySelector(" + JsonSerializer.Serialize(selector) +
            ");if(!b||b.disabled)return false;b.click();return true})()") != "true")
            throw new InvalidOperationException("Synthetic UI action unavailable");
    }

    public async Task<bool> Ack()
    {
        if (await Is("window.__kotQ2ParentAck===true")) return true;
        await Evaluate("(()=>{if(!window.__kotQ2ParentAckInFlight){window.__kotQ2ParentAckInFlight=true;api('/offline/v1/status').then(v=>{window.__kotQ2ParentAck=!!v.synced_at}).catch(()=>{}).finally(()=>{window.__kotQ2ParentAckInFlight=false})}return true})()");
        return false;
    }

    public async Task<bool> Step(string phase)
    {
        if (phase is "parentOffline" or "parentPersist" or "parentReconnect")
        {
            bool offline = phase != "parentReconnect";
            string availability = offline ? "&&offlineMode&&!AdminConnection.current()" : "&&!offlineMode&&AdminConnection.current()";
            if (step == 0)
            {
                Stage = "parent stored planning and authenticated connectivity";
                if (!await Is(ParentStored + availability + "&&!document.querySelector('#modal').open&&" + NoDraft)) return false;
                await Click("#nav a[href='#today']");
                step++;
                return false;
            }
            if (step == 1)
            {
                Stage = "read-only parent dashboard";
                if (offline && !await Is("document.querySelector('#parent-off-child')&&document.querySelector('#main').innerText.includes('Q2 routine')&&document.querySelector('#main').innerText.includes('Other private routine')&&!document.querySelector('[data-action=toggle],[data-off-window]')")) return false;
                if (!await Is(ParentStored + availability)) return false;
                await Click("#nav a[href='#routines']");
                step++;
                return false;
            }
            if (step == 2)
            {
                Stage = "open real new-routine form";
                if (!await Is("document.querySelector('[data-action=edit-routine][data-id=\"\"]')&&!document.querySelector('#modal').open")) return false;
                await Click("[data-action=edit-routine][data-id=\"\"]");
                step++;
                return false;
            }
            if (step == 3)
            {
                Stage = "fresh form and save availability";
                if (!await Is(ParentStored + availability + "&&document.querySelector('#modal').open&&" + Name + "?.value===''&&" +
                    Save + "?.disabled===" + (offline ? "true" : "false") + "&&" + NoDraft)) return false;
                if (phase != "parentOffline") { await Click("#cancel"); return true; }
                // Try keyboard/programmatic submission of an actual unsaved form.
                // Do not call the editor handler directly or alter connection state.
                if (await Evaluate("(()=>{const n=" + Name + ";n.value='" + Draft + "';n.dispatchEvent(new Event('input',{bubbles:true}));return !" +
                    Editor + ".dispatchEvent(new Event('submit',{bubbles:true,cancelable:true}))})()") != "true")
                    throw new InvalidOperationException("Offline submission was not prevented");
                step++;
                return false;
            }
            Stage = "blocked offline submission remains transient";
            return await Is(ParentStored + availability + "&&document.querySelector('#modal').open&&" + Save + "?.disabled===true&&" + Name +
                "?.value==='" + Draft + "'&&" + NoDraft);
        }
        if (phase is "parentSwitch" or "switchedOffline")
        {
            long uid = fixture.GetProperty("switch_uid").GetInt64();
            long occurrence = fixture.GetProperty("switch_occurrence").GetInt64();
            // Child cold-start restores the persisted association, not the online paired global.
            string child = signed + "&&me?.id===" + uid + "&&me.role==='child'&&" +
                Saved + "?.paired===true&&" +
                Saved + "?.user.id===me.id&&" + Saved + ".user.role==='child'&&" + Saved + ".window.user_id===me.id&&" +
                Saved + ".window.role==='child'&&" + Saved + ".window.tasks.length===30&&" +
                Saved + ".window.tasks.every(t=>t.title==='Other private routine')&&" + Saved + ".queue.length===0&&" +
                "OfflineWindow.fresh(" + Saved + ".window)&&!document.querySelector('#main').innerText.includes('Q2 routine')&&" + NoDraft;
            if (phase == "switchedOffline")
            {
                Stage = "switched child's isolated persisted window";
                if (!await Is(child + "&&offlineMode")) return false;
                Stage = "switched child's offline task control";
                return await Is(child + "&&offlineMode&&document.querySelector('[data-off-window=\"" + occurrence + "\"]')?.checked===false");
            }
            if (step == 0)
            {
                Stage = "explicit logout of the parent";
                if (!await Is(ParentStored + "&&!offlineMode&&AdminConnection.current()")) return false;
                await Click("#logout"); step++; return false;
            }
            if (step == 1)
            {
                Stage = "parent cache inaccessible before reassociation";
                if (!await Is(signed + "&&me===null&&!OfflineWindow.get()&&document.querySelector('#login')&&!document.querySelector('#main').innerText.includes('Q2 routine')&&!document.querySelector('#main').innerText.includes('Other private routine')")) return false;
                await Click("#pair-open"); step++; return false;
            }
            if (step == 2)
            {
                Stage = "explicit other-child invitation";
                if (!await Is("document.querySelector('#pair-token')&&document.querySelector('#pair-form button')?.disabled===false")) return false;
                string token = fixture.GetProperty("switch_token").GetString()!;
                if (!Regex.IsMatch(token, @"\A[A-Za-z0-9_-]{43}\z")) throw new InvalidOperationException("Invalid synthetic token");
                if (await Evaluate("(()=>{document.querySelector('#pair-token').value=" + JsonSerializer.Serialize(token) + ";return true})()") != "true")
                    throw new InvalidOperationException("Invitation input failed");
                await Click("#pair-form button"); step++; return false;
            }
            Stage = "only the new child's data and acknowledged window";
            return await Is(child + "&&!offlineMode&&paired===true&&document.querySelector('[data-action=toggle][data-id=\"" + occurrence + "\"]')?.getAttribute('aria-pressed')==='false'") && await Ack();
        }
        throw new InvalidOperationException("Unknown parent lifecycle phase");
    }
}
