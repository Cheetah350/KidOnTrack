#import <WebKit/WebKit.h>

NS_ASSUME_NONNULL_BEGIN
// Invoke the public Objective-C API in the isolated migration content world.
FOUNDATION_EXPORT void KOTRunMigrationScript(WKWebView *view, NSString *body,
    NSDictionary<NSString *, id> *arguments,
    void (^completion)(id _Nullable value, NSError * _Nullable error));
NS_ASSUME_NONNULL_END
