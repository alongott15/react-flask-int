import Foundation
import UserNotifications

/// Local mission reminders at the pilot's reminder time, for the next two weeks of planned runs.
@MainActor
final class Notifications {
    static let shared = Notifications()
    private let center = UNUserNotificationCenter.current()
    private static let key = "remindersEnabled"
    private static let prefix = "mission-"

    var enabled: Bool {
        get { UserDefaults.standard.bool(forKey: Self.key) }
        set { UserDefaults.standard.set(newValue, forKey: Self.key) }
    }

    func requestAndEnable(app: AppModel) async -> Bool {
        let granted = (try? await center.requestAuthorization(options: [.alert, .sound, .badge])) ?? false
        enabled = granted
        if granted { await reschedule(app: app) }
        return granted
    }

    func disable() {
        enabled = false
        clearAll()
    }

    func clearAll() {
        center.getPendingNotificationRequests { reqs in
            let ids = reqs.map(\.identifier).filter { $0.hasPrefix(Self.prefix) }
            UNUserNotificationCenter.current().removePendingNotificationRequests(withIdentifiers: ids)
        }
    }

    func refreshIfEnabled(app: AppModel) {
        guard enabled else { return }
        Task { await reschedule(app: app) }
    }

    func reschedule(app: AppModel) async {
        guard enabled, let user = app.user else { return }
        guard let plan: Plan = try? await app.api.get("/plan") else { return }
        clearAll()
        let parts = user.profile.reminderTime.split(separator: ":").compactMap { Int($0) }
        let hour = parts.first ?? 7, minute = parts.count > 1 ? parts[1] : 0
        let today = Fmt.isoDate(Date())
        let horizon = Fmt.addDays(today, 14)
        let upcoming = plan.workouts.filter { $0.date >= today && $0.date <= horizon && !$0.isDone && $0.status != "skipped" }
        for m in upcoming.prefix(20) {
            var comps = Fmt.calendar.dateComponents([.year, .month, .day], from: Fmt.parseDate(m.date))
            comps.hour = hour
            comps.minute = minute
            guard let fire = Fmt.calendar.date(from: comps), fire > Date() else { continue }
            let content = UNMutableNotificationContent()
            content.title = m.isBoss ? "Boss fight today" : (m.isRun ? "Mission today" : "Droid maintenance")
            content.body = "\(m.title) · \(Fmt.missionTarget(m, user.profile.units))"
            content.sound = .default
            content.threadIdentifier = "missions"
            let trigger = UNCalendarNotificationTrigger(dateMatching: comps, repeats: false)
            try? await center.add(UNNotificationRequest(identifier: Self.prefix + m.id, content: content, trigger: trigger))
        }
    }
}
