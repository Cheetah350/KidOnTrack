'use strict';
// Executed only in a native-supplied inert document at the existing origin.
// Never read or modify cookies, localStorage or IndexedDB here.
async function cleanExecutableCache(verifyOnly, sw, caches, origin){
    const registrations=await sw.getRegistrations();
    const names=await caches.keys();
    if(registrations.length>32||names.length>64||registrations.some(r=>new URL(r.scope).origin!==origin))return false;
    if(verifyOnly)return !sw.controller&&!registrations.length&&!names.some(n=>n.startsWith('kidontrack-shell-'));
    for(const registration of registrations)await registration.unregister();
    for(const name of names)if(name.startsWith('kidontrack-shell-'))await caches.delete(name);
    return !(await sw.getRegistrations()).length&&!(await caches.keys()).some(n=>n.startsWith('kidontrack-shell-'));
}
