import SwiftUI
import WidgetKit

struct Entry: TimelineEntry {
    let date: Date
    let snapshot: Snapshot?
}

struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> Entry { Entry(date: Date(), snapshot: nil) }

    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        let date = Date()
        completion(Entry(date: date, snapshot: Snapshot.load(at: date)))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        let date = Date()
        let snapshot = Snapshot.load(at: date)
        var entries = [Entry(date: date, snapshot: snapshot)]
        if let snapshot {
            let expiration = snapshot.saved + Snapshot.maxAge
            if snapshot.next > date.timeIntervalSince1970 && snapshot.next < expiration {
                entries.append(Entry(date: Date(timeIntervalSince1970: snapshot.next), snapshot: snapshot))
            }
            entries.append(Entry(date: Date(timeIntervalSince1970: expiration), snapshot: nil))
        }
        let policy: TimelineReloadPolicy = snapshot == nil ? .after(date.addingTimeInterval(1800)) : .atEnd
        completion(Timeline(entries: entries, policy: policy))
    }
}

struct ProgressViewContent: View {
    let entry: Entry

    var body: some View {
        let green = Color(red: 0.09, green: 0.41, blue: 0.32)
        if #available(iOS 17.0, *) {
            content.containerBackground(for: .widget) { green }
        } else {
            content.padding().background(green)
        }
    }

    private var content: some View {
        VStack(alignment: .leading) {
            Text("KidOnTrack").font(.headline)
            Text(entry.snapshot.map { "\($0.done) / \($0.total)" } ?? "—").font(.largeTitle.bold())
            if let time = entry.snapshot?.next, time > entry.date.timeIntervalSince1970 {
                Text(Date(timeIntervalSince1970: time), style: .time).font(.caption)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .foregroundStyle(.white)
    }
}

@main
struct KidOnTrackWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "KidOnTrack", provider: Provider()) { entry in
            ProgressViewContent(entry: entry)
        }
        .configurationDisplayName("KidOnTrack")
        .description("Daily progress and next departure")
        .supportedFamilies([.systemSmall, .systemMedium])
    }
}
