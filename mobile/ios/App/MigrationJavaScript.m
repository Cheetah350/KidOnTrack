#import "MigrationJavaScript.h"

void KOTRunMigrationScript(WKWebView *view, NSString *body, NSDictionary<NSString *, id> *arguments,
                           void (^completion)(id, NSError *)) {
    [view callAsyncJavaScript:body arguments:arguments inFrame:nil
               inContentWorld:WKContentWorld.defaultClientWorld completionHandler:completion];
}
