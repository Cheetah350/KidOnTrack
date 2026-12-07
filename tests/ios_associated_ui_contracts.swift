import Foundation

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
        print("iOS associated UI selector grammar: \(count) contracts passed")
    }
}
