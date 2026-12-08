import Foundation
#if canImport(CoreGraphics)
import CoreGraphics
#endif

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

    // A horizontal gesture must start inside the visible navigation row,
    // not in the frame of a link that WebKit has scrolled out of view.
    static func navigationSwipe(viewport: CGRect, anchor: CGRect, towardEarlier: Bool) -> (start: CGPoint, end: CGPoint)? {
        guard viewport.width >= 120, viewport.height >= 44,
              viewport.width.isFinite, viewport.height.isFinite,
              viewport.minX.isFinite, viewport.minY.isFinite else { return nil }
        let visible = viewport.intersection(anchor)
        guard !visible.isNull, visible.width >= 16, visible.height >= 16,
              visible.midY.isFinite else { return nil }
        let y = (visible.midY - viewport.minY) / viewport.height
        let left = CGPoint(x: 0.22, y: y), right = CGPoint(x: 0.78, y: y)
        return towardEarlier ? (left, right) : (right, left)
    }

    // Real touch point, derived only from the visible part of a field.
    static func visibleFieldPoint(viewport: CGRect, field: CGRect) -> CGPoint? {
        guard !viewport.isInfinite, !field.isInfinite, !viewport.isNull, !field.isNull,
              [viewport.minX, viewport.minY, viewport.width, viewport.height,
               field.minX, field.minY, field.width, field.height].allSatisfy({ $0.isFinite }),
              viewport.width > 0, viewport.height > 0, field.width > 0, field.height > 0 else { return nil }
        let visible = viewport.intersection(field)
        guard !visible.isNull, visible.width >= 24, visible.height >= 18 else { return nil }
        return CGPoint(x: (visible.midX - viewport.minX) / viewport.width,
                       y: (visible.midY - viewport.minY) / viewport.height)
    }

    // An existing text field without a placeholder may expose nil or an
    // empty string in AX. Unexpected non-text values must not count as empty.
    static func emptyTextValue(_ value: Any?) -> Bool {
        value == nil || (value as? String) == ""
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
