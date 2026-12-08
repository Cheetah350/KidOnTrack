import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

@main struct AssociatedUIContracts {
    static func main() {
        let title = "Q2 routine"
        let open = AssociatedUIContract.actionLabels(["Complete", "Terminer", "Voltooien"], title: title)
        let done = AssociatedUIContract.actionLabels(["Cancel", "Annuler", "Annuleren"], title: title)
        let normalize = AssociatedUIContract.normalized
        var count = 0
        func check(_ condition: Bool) { precondition(condition); count += 1 }
        for name in ["Complete : Q2 routine", "Complete:Q2 routine", "Complete\u{00a0}:\u{00a0}Q2 routine", "Terminer : Q2 routine", "Voltooien : Q2 routine"] {
            check(open.contains(normalize(name)))
            check(!done.contains(normalize(name)))
        }
        for name in ["Q2 routine", "Complete", "Complete : Other private routine", "Incomplete : Q2 routine", "Complete : Q2 routine 2", "Cancel : Q2 routine", "Complete : not Q2 routine"] {
            check(!open.contains(normalize(name)))
        }
        check(done.contains(normalize("Cancel : Q2 routine")))
        check(!done.contains(normalize("Complete : Q2 routine")))
        let zero = AssociatedUIContract.pendingLabels(["pending change(s)", "modification(s) à synchroniser"], count: 0)
        let one = AssociatedUIContract.pendingLabels(["pending change(s)", "modification(s) à synchroniser"], count: 1)
        check(zero.contains(normalize("0 pending change(s)")))
        check(one.contains(normalize("1\u{00a0}modification(s) à synchroniser")))
        check(!zero.contains(normalize("10 pending change(s)")))
        check(!zero.contains(normalize("1 pending change(s)")))
        check(!one.contains(normalize("11 pending change(s)")))
        for value: Any in ["1", "Checked", "on", NSNumber(value: 1)] { check(AssociatedUIContract.checkedValue(value) == true) }
        for value: Any in ["0", "Unchecked", "off", NSNumber(value: 0)] { check(AssociatedUIContract.checkedValue(value) == false) }
        for value: Any? in [nil, "", "unknown", NSNumber(value: 1.5), NSNumber(value: 0.4), NSNumber(value: 2)] { check(AssociatedUIContract.checkedValue(value) == nil) }
        let viewport = CGRect(x: 10, y: 80, width: 390, height: 720)
        let anchor = CGRect(x: 310, y: 130, width: 80, height: 44)
        let earlier = AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: anchor, towardEarlier: true)!
        let later = AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: anchor, towardEarlier: false)!
        check(earlier.start.x < earlier.end.x && later.start.x > later.end.x)
        check(earlier.start == later.end && earlier.end == later.start)
        check(earlier.start.y == earlier.end.y && earlier.start.y == (anchor.midY - viewport.minY) / viewport.height)
        check(AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: CGRect(x: -100, y: 130, width: 80, height: 44), towardEarlier: true) == nil)
        check(AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: CGRect(x: 30, y: 40, width: 80, height: 20), towardEarlier: true) == nil)
        check(AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: CGRect(x: 395, y: 130, width: 80, height: 44), towardEarlier: true) == nil)
        check(AssociatedUIContract.navigationSwipe(viewport: .zero, anchor: anchor, towardEarlier: false) == nil)
        check(AssociatedUIContract.navigationSwipe(viewport: viewport, anchor: CGRect(x: 0, y: 130, width: 40, height: 44), towardEarlier: true) != nil)
        let field = CGRect(x: 30, y: 200, width: 300, height: 44)
        let point = AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: field)!
        check(point == CGPoint(x: (field.midX - viewport.minX) / viewport.width, y: (field.midY - viewport.minY) / viewport.height))
        let clipped = CGRect(x: 0, y: 200, width: 40, height: 44)
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: clipped) == CGPoint(x: 15.0 / 390, y: (clipped.midY - viewport.minY) / viewport.height))
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: CGRect(x: 30, y: 820, width: 300, height: 44)) == nil)
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: CGRect(x: 395, y: 200, width: 300, height: 44)) == nil)
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: CGRect(x: 30, y: 790, width: 300, height: 44)) == nil)
        check(AssociatedUIContract.visibleFieldPoint(viewport: .zero, field: field) == nil)
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: .null) == nil)
        check(AssociatedUIContract.visibleFieldPoint(viewport: viewport, field: .infinite) == nil)
        for value: Any? in [nil, ""] { check(AssociatedUIContract.emptyTextValue(value)) }
        for value: Any in [" ", "Q2 offline draft sentinel", NSNumber(value: 0), true] { check(!AssociatedUIContract.emptyTextValue(value)) }
        print("iOS associated UI selector grammar: \(count) contracts passed")
    }
}
