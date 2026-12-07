import Foundation

// Pure selector grammar shared with the portable Foundation contracts. Match
// the accessible name of the actual action, not merely a title or a prefix.
enum AssociatedUIContract {
    static func normalized(_ value: String) -> String {
        value.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ")
            .replacingOccurrences(of: " :", with: ":")
            .replacingOccurrences(of: ": ", with: ":")
    }

    static func actionLabels(_ translations: [String], title: String) -> Set<String> {
        Set(translations.map { normalized($0 + " : " + title) })
    }

    static func pendingLabels(_ translations: [String], count: Int) -> Set<String> {
        Set(translations.map { normalized(String(count) + " " + $0) })
    }

    static func checkedValue(_ value: Any?) -> Bool? {
        if let number = value as? NSNumber {
            if number.doubleValue == 0 { return false }
            if number.doubleValue == 1 { return true }
        }
        switch (value as? String)?.lowercased() {
        case "1", "checked", "on": return true
        case "0", "unchecked", "off": return false
        default: return nil
        }
    }
}
