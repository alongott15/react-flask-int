import Charts
import MapKit
import SwiftUI
import UniformTypeIdentifiers

/// Every run, newest first, with weekly volume and personal bests.
struct LogbookView: View {
    @Environment(AppModel.self) private var app
    @State private var runs = Remote<RunList>("/runs?limit=100")
    @State private var stats = Remote<Stats>("/stats")
    @State private var showLog = false
    @State private var showHealth = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let s = stats.value { statsSection(s) }
                RemoteView(remote: runs) { list in
                    if list.runs.isEmpty {
                        EmptyStateView(icon: "book.closed", title: "No runs yet",
                                       text: "Launch a mission, log a run by hand, or import from Apple Health.")
                            .holo()
                    } else {
                        LazyVStack(spacing: 10) {
                            ForEach(list.runs) { r in
                                NavigationLink { RunDetailView(runId: r.id) } label: { RunRow(run: r, units: app.units) }
                                    .buttonStyle(.plain)
                            }
                        }
                    }
                }
            }
            .padding(Theme.gutter)
        }
        .refreshable { await reload() }
        .screen("Logbook")
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Menu {
                    Button { showLog = true } label: { Label("Log a run", systemImage: "square.and.pencil") }
                    if HealthKitManager.available {
                        Button { showHealth = true } label: { Label("Import from Apple Health", systemImage: "heart.fill") }
                    }
                } label: { Image(systemName: "plus.circle.fill") }
                .accessibilityLabel("Add run")
            }
        }
        .sheet(isPresented: $showLog) { NavigationStack { LogRunView(mission: nil) } }
        .sheet(isPresented: $showHealth) { NavigationStack { HealthImportView() } }
        .task(id: app.dataVersion) { await reload() }
    }

    private func reload() async {
        await runs.refresh()
        await stats.refresh()
    }

    @ViewBuilder
    private func statsSection(_ s: Stats) -> some View {
        let units = app.units
        VStack(alignment: .leading, spacing: 10) {
            Kicker("Weekly volume (\(Fmt.unit(units)))")
            Chart {
                ForEach(s.weeks.suffix(12), id: \.start) { w in
                    BarMark(x: .value("Week", Fmt.parseDate(w.start), unit: .weekOfYear),
                            y: .value("Distance", units == .mi ? w.km / Fmt.kmPerMile : w.km))
                        .foregroundStyle(Theme.blade(app.blade).gradient)
                        .cornerRadius(4)
                    if w.plannedKm > 0 {
                        RuleMark(xStart: .value("Week", Fmt.parseDate(w.start)),
                                 xEnd: .value("End", Fmt.parseDate(Fmt.addDays(w.start, 6))),
                                 y: .value("Planned", units == .mi ? w.plannedKm / Fmt.kmPerMile : w.plannedKm))
                            .foregroundStyle(Theme.gold.opacity(0.7))
                            .lineStyle(StrokeStyle(lineWidth: 1.5, dash: [3, 3]))
                    }
                }
            }
            .chartXAxis { AxisMarks(values: .stride(by: .weekOfYear, count: 2)) { _ in AxisValueLabel(format: .dateTime.month(.abbreviated).day()) } }
            .chartYAxis { AxisMarks(position: .leading) }
            .frame(height: 150)
            HStack(spacing: 6) {
                Circle().fill(Theme.blade(app.blade)).frame(width: 8, height: 8)
                Text("Run").font(AppFont.body(11)).foregroundStyle(Theme.textDim)
                Rectangle().fill(Theme.gold).frame(width: 12, height: 2).padding(.leading, 8)
                Text("Planned").font(AppFont.body(11)).foregroundStyle(Theme.textDim)
            }
        }
        .holo()
        let bests: [(String, Best?)] = [("5K", s.bests.fiveK), ("10K", s.bests.tenK), ("Half", s.bests.half), ("Marathon", s.bests.marathon)]
        if bests.contains(where: { $0.1 != nil }) {
            VStack(alignment: .leading, spacing: 10) {
                Kicker("Best efforts (estimated)")
                LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 12) {
                    ForEach(bests, id: \.0) { name, b in
                        StatTile(label: name, value: b.map { Fmt.clock($0.estimatedSec) } ?? "—", color: b == nil ? Theme.textFaint : Theme.text)
                    }
                }
            }
            .holo()
        }
    }
}

struct RunRow: View {
    var run: RunSummary
    var units: Units
    @Environment(\.bladeName) private var blade

    var body: some View {
        HStack(spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: 12, style: .continuous).fill(Color.white.opacity(0.04))
                if let p = run.routePreview, !p.isEmpty {
                    RouteThumb(polyline: p, color: Theme.blade(blade)).padding(6)
                } else {
                    Image(systemName: KindIcon.symbol(run.workoutKind)).foregroundStyle(Theme.textDim)
                }
            }
            .frame(width: 56, height: 56)
            VStack(alignment: .leading, spacing: 3) {
                Text(run.workoutTitle ?? (run.source == "gpx" ? "Imported run" : "Free run"))
                    .font(AppFont.body(16, .semibold)).foregroundStyle(Theme.text).lineLimit(1)
                Text(Fmt.longDate(run.localDate)).font(AppFont.body(13)).foregroundStyle(Theme.textDim)
            }
            Spacer()
            VStack(alignment: .trailing, spacing: 3) {
                Text("\(Fmt.dist(run.distanceKm, units, digits: 2)) \(Fmt.unit(units))").font(AppFont.display(16)).foregroundStyle(Theme.text)
                Text(Fmt.clock(Double(run.durationSec))).font(AppFont.body(13)).foregroundStyle(Theme.textDim).monospacedDigit()
            }
        }
        .holo(padding: 10)
        .accessibilityElement(children: .combine)
    }
}

struct RunDetailView: View {
    var runId: String
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var run: RunDetail?
    @State private var error: Error?
    @State private var confirmDelete = false
    @State private var editing = false
    @State private var gpxURL: URL?

    var body: some View {
        ScrollView {
            if let r = run { content(r) } else if let error { ErrorStateView(error: error) { await load() } } else { LoadingView() }
        }
        .screen(run.map { Fmt.shortDate($0.localDate) })
        .toolbar {
            if let r = run {
                ToolbarItem(placement: .topBarTrailing) {
                    Menu {
                        Button { editing = true } label: { Label("Edit effort & notes", systemImage: "pencil") }
                        if let gpxURL { ShareLink(item: gpxURL) { Label("Share GPX", systemImage: "square.and.arrow.up") } }
                        Button(role: .destructive) { confirmDelete = true } label: { Label("Delete run", systemImage: "trash") }
                    } label: { Image(systemName: "ellipsis.circle") }
                    .onAppear { makeGPX(r) }
                }
            }
        }
        .confirmationDialog("Delete this run? XP from it will be removed.", isPresented: $confirmDelete, titleVisibility: .visible) {
            Button("Delete", role: .destructive) { Task { await delete() } }
        }
        .sheet(isPresented: $editing) {
            if let r = run { EditRunSheet(run: r) { updated in run = updated } }
        }
        .task { await load() }
    }

    private func load() async {
        do { run = try await app.api.get("/runs/\(runId)"); error = nil } catch { self.error = error }
    }

    @ViewBuilder
    private func content(_ r: RunDetail) -> some View {
        let units = app.units
        VStack(alignment: .leading, spacing: 16) {
            VStack(alignment: .leading, spacing: 4) {
                Text(r.workoutTitle ?? "Free run").font(AppFont.display(26)).foregroundStyle(Theme.text)
                Text(Fmt.dateTime(r.startedAt)).font(AppFont.body(14)).foregroundStyle(Theme.textDim)
            }
            if let route = r.route, !route.isEmpty {
                RouteMap(coordinates: Geo.decodePolyline(route), color: Theme.blade(app.blade))
                    .frame(height: 260)
                    .clipShape(RoundedRectangle(cornerRadius: Theme.radiusLg, style: .continuous))
            }
            LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], spacing: 14) {
                StatTile(label: "Distance", value: Fmt.dist(r.distanceKm, units, digits: 2), unit: Fmt.unit(units))
                StatTile(label: "Moving time", value: Fmt.clock(Double(r.durationSec)))
                StatTile(label: "Avg pace", value: Fmt.pace(Double(r.durationSec) / max(r.distanceKm, 0.01), units), unit: Fmt.paceUnit(units))
                if let e = r.elevationGainM { StatTile(label: "Climb", value: "\(Int(e))", unit: "m") }
                if let hr = r.avgHr { StatTile(label: "Avg HR", value: "\(Int(hr))", unit: "bpm") }
                if let rpe = r.rpe { StatTile(label: "Effort", value: "\(rpe)/10", color: RPE.color(rpe)) }
            }
            .holo(hud: true)
            if !r.splits.isEmpty {
                VStack(alignment: .leading, spacing: 10) {
                    Kicker("Splits (per km)")
                    Chart {
                        ForEach(Array(r.splits.enumerated()), id: \.offset) { i, s in
                            BarMark(x: .value("Km", i + 1), y: .value("Pace", s / 60))
                                .foregroundStyle(s <= (r.splits.min() ?? s) + 1 ? Theme.gold : Theme.blade(app.blade))
                                .cornerRadius(3)
                        }
                    }
                    .chartYAxisLabel("min/km")
                    .frame(height: 140)
                    ForEach(Array(r.splits.enumerated()), id: \.offset) { i, s in
                        HStack {
                            Text("Km \(i + 1)").font(AppFont.body(14)).foregroundStyle(Theme.textDim)
                            Spacer()
                            Text(Fmt.clock(s)).font(AppFont.display(15)).foregroundStyle(Theme.text).monospacedDigit()
                        }
                    }
                }
                .holo()
            }
            if let n = r.notes {
                VStack(alignment: .leading, spacing: 6) {
                    Kicker("Notes")
                    Text(n).font(AppFont.body(15)).foregroundStyle(Theme.text)
                }
                .holo()
            }
            Label(r.source == "gps" ? "Tracked with GPS" : r.source == "gpx" ? "Imported from GPX / Health" : "Logged manually",
                  systemImage: r.source == "manual" ? "square.and.pencil" : "location.fill")
                .font(AppFont.body(13)).foregroundStyle(Theme.textFaint)
        }
        .padding(Theme.gutter)
    }

    private func delete() async {
        do {
            let _: OK = try await app.api.delete("/runs/\(runId)")
            app.show("Run deleted.")
            await app.didChangeData()
            dismiss()
        } catch { app.handle(error) }
    }

    /// Builds a GPX file from the route for sharing.
    private func makeGPX(_ r: RunDetail) {
        guard gpxURL == nil, let route = r.route, !route.isEmpty else { return }
        let coords = Geo.decodePolyline(route)
        var gpx = "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<gpx version=\"1.1\" creator=\"Rebel Run\" xmlns=\"http://www.topografix.com/GPX/1/1\">\n<trk><name>Rebel Run \(r.localDate)</name><type>running</type><trkseg>\n"
        for c in coords { gpx += String(format: "<trkpt lat=\"%.6f\" lon=\"%.6f\"/>\n", c.latitude, c.longitude) }
        gpx += "</trkseg></trk>\n</gpx>\n"
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("rebel-run-\(r.localDate).gpx")
        if (try? gpx.write(to: url, atomically: true, encoding: .utf8)) != nil { gpxURL = url }
    }
}

struct RouteMap: View {
    var coordinates: [CLLocationCoordinate2D]
    var color: Color
    var body: some View {
        Map(initialPosition: .automatic, interactionModes: [.pan, .zoom]) {
            MapPolyline(coordinates: coordinates)
                .stroke(color, style: StrokeStyle(lineWidth: 5, lineCap: .round, lineJoin: .round))
            if let first = coordinates.first {
                Annotation("Start", coordinate: first) { Circle().fill(Theme.ok).frame(width: 12, height: 12).overlay(Circle().stroke(.white, lineWidth: 2)) }
            }
            if let last = coordinates.last {
                Annotation("Finish", coordinate: last) { Image(systemName: "flag.checkered.circle.fill").foregroundStyle(.white, Theme.danger).font(.title2) }
            }
        }
        .mapStyle(.standard(elevation: .realistic, emphasis: .muted, pointsOfInterest: .excludingAll))
    }
}

struct EditRunSheet: View {
    var run: RunDetail
    var onSave: (RunDetail) -> Void
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var rpe: Int?
    @State private var notes = ""

    var body: some View {
        NavigationStack {
            VStack(alignment: .leading, spacing: 16) {
                FieldLabel(text: "Effort")
                ScalePicker(range: 1...10, value: $rpe, color: RPE.color)
                FieldLabel(text: "Notes")
                TextField("", text: $notes, axis: .vertical).lineLimit(3...6).holoField()
                AsyncButton {
                    do {
                        let trimmed = notes.trimmingCharacters(in: .whitespacesAndNewlines)
                        let updated: RunDetail = try await app.api.postJSON("/runs/\(run.id)", json: [
                            "rpe": rpe.map { $0 as Any } ?? NSNull(), "notes": trimmed.isEmpty ? NSNull() : trimmed,
                        ], method: "PATCH")
                        onSave(updated)
                        dismiss()
                    } catch { app.handle(error) }
                } label: { Text("Save") }
                .buttonStyle(.blade)
                Spacer()
            }
            .padding(Theme.gutter)
            .screen("Edit run")
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .onAppear { rpe = run.rpe; notes = run.notes ?? "" }
        }
        .presentationDetents([.medium, .large])
    }
}

/// Log a run by hand, or import a GPX file.
struct LogRunView: View {
    var mission: Mission?
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var date = Date()
    @State private var distance = ""
    @State private var hours = ""
    @State private var minutes = ""
    @State private var seconds = ""
    @State private var rpe: Int?
    @State private var notes = ""
    @State private var importing = false
    @State private var error: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let mission {
                    Chip(text: mission.title, color: Theme.blade(app.blade), icon: KindIcon.symbol(mission.kind))
                }
                DatePicker("Start", selection: $date, in: ...Date()).font(AppFont.body(16, .medium)).holo(padding: 12)
                FieldLabel(text: "Distance (\(Fmt.unit(app.units)))")
                TextField("", text: $distance, prompt: Text("e.g. 5.2").foregroundStyle(Theme.textFaint)).keyboardType(.decimalPad).holoField()
                FieldLabel(text: "Moving time")
                HStack {
                    TextField("", text: $hours, prompt: Text("h").foregroundStyle(Theme.textFaint)).keyboardType(.numberPad).holoField()
                        .accessibilityLabel("Hours")
                    TextField("", text: $minutes, prompt: Text("min").foregroundStyle(Theme.textFaint)).keyboardType(.numberPad).holoField()
                        .accessibilityLabel("Minutes")
                    TextField("", text: $seconds, prompt: Text("sec").foregroundStyle(Theme.textFaint)).keyboardType(.numberPad).holoField()
                        .accessibilityLabel("Seconds")
                }
                FieldLabel(text: "Effort")
                ScalePicker(range: 1...10, value: $rpe, color: RPE.color)
                FieldLabel(text: "Notes")
                TextField("", text: $notes, axis: .vertical).lineLimit(2...4).holoField()
                if let error { Label(error, systemImage: "exclamationmark.triangle.fill").font(AppFont.body(14)).foregroundStyle(Theme.danger) }
                AsyncButton { await save() } label: { Text("Save run") }.buttonStyle(.blade)
                Button { importing = true } label: { Label("Import a GPX file", systemImage: "doc.badge.plus") }
                    .buttonStyle(.bladeGhost)
                Text("GPX files from Garmin, Strava, Coros and most watches work. Routes stay on your server.")
                    .font(AppFont.body(12)).foregroundStyle(Theme.textFaint)
            }
            .padding(Theme.gutter)
        }
        .scrollDismissesKeyboard(.interactively)
        .keyboardDoneButton()
        .screen("Log a run")
        .toolbar {
            if mission == nil { ToolbarItem(placement: .cancellationAction) { Button("Close") { dismiss() } } }
        }
        .fileImporter(isPresented: $importing, allowedContentTypes: [UTType(filenameExtension: "gpx") ?? .xml, .xml]) { result in
            if case let .success(url) = result { Task { await importGPX(url) } }
        }
    }

    private var durationSec: Int {
        (Int(hours) ?? 0) * 3600 + (Int(minutes) ?? 0) * 60 + (Int(seconds) ?? 0)
    }

    private func save() async {
        error = nil
        guard let v = Double(distance.replacingOccurrences(of: ",", with: ".")), v > 0 else { error = "Enter a distance."; return }
        guard durationSec >= 30 else { error = "Enter how long you ran."; return }
        var body: [String: Any] = [
            "client_id": UUID().uuidString.lowercased(),
            "started_at": Fmt.isoTimestamp(date),
            "distance_km": (Fmt.toKm(v, app.units) * 1000).rounded() / 1000,
            "duration_sec": durationSec,
            "source": "manual",
        ]
        if let rpe { body["rpe"] = rpe }
        let n = notes.trimmingCharacters(in: .whitespacesAndNewlines)
        if !n.isEmpty { body["notes"] = n }
        if let mission { body["workout_id"] = mission.id }
        do {
            let result: RunSaveResponse = try await app.api.postJSON("/runs", json: body)
            await finish(result)
        } catch { self.error = error.localizedDescription }
    }

    private func importGPX(_ url: URL) async {
        error = nil
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        guard let data = try? Data(contentsOf: url) else { error = "Couldn't read that file."; return }
        guard data.count <= 10_000_000 else { error = "That file is too large (max 10 MB)."; return }
        var fields: [String: String] = [:]
        if let mission { fields["workout_id"] = mission.id }
        do {
            let result: RunSaveResponse = try await app.api.upload("/runs/import", fileData: data, filename: url.lastPathComponent, fields: fields)
            await finish(result)
        } catch { self.error = error.localizedDescription }
    }

    private func finish(_ result: RunSaveResponse) async {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
        dismiss()
        await app.didChangeData()
        if result.reward != nil { app.reward = result } else { app.show(result.duplicate ? "Already in your logbook." : result.title) }
    }
}

/// Import running workouts recorded by Apple Watch or other apps.
struct HealthImportView: View {
    @Environment(AppModel.self) private var app
    @Environment(\.dismiss) private var dismiss
    @State private var runs: [HealthKitManager.ImportableRun]?
    @State private var error: String?
    @State private var imported: Set<UUID> = []

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Text("Runs from the last 30 days. Already-imported runs are skipped automatically.")
                    .font(AppFont.body(14)).foregroundStyle(Theme.textDim)
                if let error { Text(error).font(AppFont.body(14)).foregroundStyle(Theme.danger) }
                if let runs {
                    if runs.isEmpty {
                        EmptyStateView(icon: "heart", title: "Nothing to import", text: "No running workouts from other apps in the last 30 days.")
                    }
                    ForEach(runs) { r in
                        HStack {
                            VStack(alignment: .leading, spacing: 3) {
                                Text(r.start.formatted(date: .abbreviated, time: .shortened)).font(AppFont.body(15, .semibold)).foregroundStyle(Theme.text)
                                Text("\(Fmt.dist(r.distanceKm, app.units, digits: 2)) \(Fmt.unit(app.units)) · \(Fmt.clock(r.durationSec)) · \(r.source)")
                                    .font(AppFont.body(13)).foregroundStyle(Theme.textDim)
                            }
                            Spacer()
                            if imported.contains(r.id) {
                                Image(systemName: "checkmark.circle.fill").foregroundStyle(Theme.ok).font(.title3)
                            } else {
                                AsyncButton { await importRun(r) } label: { Text("Import") }
                                    .buttonStyle(.bladeSecondary).frame(width: 110)
                            }
                        }
                        .holo(padding: 12)
                    }
                } else if error == nil {
                    LoadingView(text: "Reading Apple Health…").frame(height: 200)
                }
            }
            .padding(Theme.gutter)
        }
        .screen("Apple Health")
        .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Done") { dismiss() } } }
        .task {
            do { runs = try await HealthKitManager.shared.recentRuns() } catch { self.error = error.localizedDescription }
        }
    }

    private func importRun(_ r: HealthKitManager.ImportableRun) async {
        do {
            let segments = try? await HealthKitManager.shared.routeSegments(for: r.workout)
            var body: [String: Any] = [
                "client_id": r.id.uuidString.lowercased(),
                "started_at": Fmt.isoTimestamp(r.start),
                "distance_km": (r.distanceKm * 1000).rounded() / 1000,
                "duration_sec": max(30, Int(r.durationSec.rounded())),
                "elapsed_sec": Int(r.end.timeIntervalSince(r.start).rounded()),
                "source": segments == nil ? "manual" : "gps",
                "notes": "Imported from \(r.source)",
            ]
            if let segments { body["segments"] = segments }
            let result: RunSaveResponse = try await app.api.postJSON("/runs", json: body)
            imported.insert(r.id)
            await app.didChangeData()
            if let reward = result.reward, reward.xpGained > 0 { app.show("Imported · +\(reward.xpGained) XP") }
        } catch { app.handle(error) }
    }
}
