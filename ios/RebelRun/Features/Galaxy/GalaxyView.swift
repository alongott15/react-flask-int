import SwiftUI

struct GalaxyView: View {
    @Environment(AppModel.self) private var app
    @State private var tab: Section = .map
    @State private var game = Remote<GameState>("/game")
    @State private var hangar = Remote<Hangar>("/hangar")

    enum Section: String, CaseIterable { case map = "Map", crew = "Crew", hangar = "Hangar", badges = "Badges" }

    var body: some View {
        ScrollView {
            VStack(spacing: 16) {
                Picker("Section", selection: $tab) {
                    ForEach(Section.allCases, id: \.self) { Text($0.rawValue) }
                }
                .pickerStyle(.segmented)
                switch tab {
                case .map: RemoteView(remote: game) { GalaxyMap(game: $0) }
                case .crew: RemoteView(remote: game) { CrewGrid(game: $0) }
                case .hangar: RemoteView(remote: hangar) { HangarView(hangar: $0) { hangar.value = $0 } }
                case .badges: RemoteView(remote: game) { BadgeGrid(game: $0) }
                }
            }
            .padding(Theme.gutter)
        }
        .refreshable { await reload() }
        .screen("Galaxy")
        .task(id: app.dataVersion) { await reload() }
    }

    private func reload() async {
        await game.refresh()
        await hangar.refresh()
    }
}

// MARK: map

struct GalaxyMap: View {
    var game: GameState
    @State private var selected: PlanetState?

    var body: some View {
        VStack(spacing: 0) {
            ForEach(Array(game.planets.enumerated()), id: \.element.code) { i, p in
                Button { selected = p } label: { planetRow(p, index: i) }
                    .buttonStyle(.plain)
                if i < game.planets.count - 1 {
                    Rectangle()
                        .fill(LinearGradient(colors: [PlanetInfo.color(p.code).opacity(0.6), PlanetInfo.color(game.planets[i + 1].code).opacity(0.6)],
                                             startPoint: .top, endPoint: .bottom))
                        .frame(width: 2, height: 26)
                        .opacity(p.status == "liberated" ? 1 : 0.3)
                        .frame(maxWidth: .infinity, alignment: i % 2 == 0 ? .leading : .trailing)
                        .padding(.horizontal, 58)
                }
            }
        }
        .sheet(item: $selected) { PlanetSheet(planet: $0, game: game) }
    }

    private func planetRow(_ p: PlanetState, index: Int) -> some View {
        let locked = p.status == "locked"
        let color = PlanetInfo.color(p.code)
        return HStack(spacing: 14) {
            if index % 2 == 1 { Spacer(minLength: 0) }
            ZStack {
                if p.status == "active" { RingGauge(value: p.progress, color: color, lineWidth: 4).frame(width: 96, height: 96) }
                PlanetView(code: p.code, size: 80, dimmed: locked)
            }
            .frame(width: 100, height: 100)
            VStack(alignment: index % 2 == 1 ? .trailing : .leading, spacing: 4) {
                Text(p.name).font(AppFont.display(19)).foregroundStyle(locked ? Theme.textFaint : color)
                Text(Fmt.phaseName(p.phase)).font(AppFont.body(13)).foregroundStyle(Theme.textDim)
                Chip(text: statusText(p), color: statusColor(p), icon: statusIcon(p))
            }
            if index % 2 == 0 { Spacer(minLength: 0) }
        }
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
    }

    private func statusText(_ p: PlanetState) -> String {
        switch p.status {
        case "liberated": return "Liberated"
        case "active": return "\(Int(p.progress * 100))% · here now"
        case "visited", "bypassed": return "Passed"
        default: return "Locked"
        }
    }
    private func statusColor(_ p: PlanetState) -> Color {
        switch p.status {
        case "liberated": return Theme.ok
        case "active": return Theme.gold
        case "visited", "bypassed": return Theme.textDim
        default: return Theme.textFaint
        }
    }
    private func statusIcon(_ p: PlanetState) -> String {
        switch p.status {
        case "liberated": return "flag.fill"
        case "active": return "location.fill"
        case "locked": return "lock.fill"
        default: return "checkmark"
        }
    }
}

struct PlanetSheet: View {
    var planet: PlanetState
    var game: GameState
    var body: some View {
        ScrollView {
            VStack(spacing: 16) {
                PlanetView(code: planet.code, size: 160, dimmed: planet.status == "locked").padding(.top, 24)
                Text(planet.name).font(AppFont.display(28)).foregroundStyle(PlanetInfo.color(planet.code))
                Text("\(planet.biome) · \(Fmt.phaseName(planet.phase))").font(AppFont.body(14)).foregroundStyle(Theme.textDim)
                Text(planet.lore).font(AppFont.body(16)).foregroundStyle(Theme.text).multilineTextAlignment(.center)
                if let s = planet.start, let e = planet.end {
                    Text("\(Fmt.shortDate(s)) – \(Fmt.shortDate(e)) · \(planet.missions) missions")
                        .font(AppFont.body(13)).foregroundStyle(Theme.textFaint)
                }
                HStack(spacing: 12) {
                    if let ally = Crew.ally(of: planet.code) { castCard(ally, label: "Ally") }
                    if let boss = Crew.boss(of: planet.code) { castCard(boss, label: "Boss") }
                }
            }
            .padding(Theme.gutter)
        }
        .background(SpaceBackground())
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    private func castCard(_ c: Character, label: String) -> some View {
        let known = planet.status != "locked"
        return VStack(spacing: 8) {
            PortraitView(code: c.code, known: known, size: 64)
            Kicker(label, color: c.isBoss ? Theme.danger : Theme.ok)
            Text(known ? c.name : "Unknown").font(AppFont.body(14, .semibold)).foregroundStyle(Theme.text).multilineTextAlignment(.center)
        }
        .holo(padding: 12)
    }
}

// MARK: crew

struct CrewGrid: View {
    var game: GameState
    @Environment(AppModel.self) private var app
    @State private var selected: Character?

    var body: some View {
        let reached = Set(game.planets.filter { $0.status != "locked" }.map(\.code))
        let met = Crew.met(reached: reached, seen: app.user?.profile.storySeen ?? [])
        VStack(alignment: .leading, spacing: 18) {
            group("Rebels & droids", Crew.all.filter { !$0.isBoss }, met: met)
            group("The Dominion", Crew.all.filter(\.isBoss), met: met)
        }
        .sheet(item: $selected) { CharacterSheet(character: $0) }
    }

    private func group(_ title: String, _ cast: [Character], met: Set<String>) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            SectionHeader(title)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 100), spacing: 12)], spacing: 12) {
                ForEach(cast) { c in
                    let known = met.contains(c.code)
                    Button { if known { selected = c } } label: {
                        VStack(spacing: 8) {
                            PortraitView(code: c.code, known: known, size: 72)
                            Text(known ? c.name : "???").font(AppFont.body(13, .semibold)).foregroundStyle(Theme.text)
                                .multilineTextAlignment(.center).lineLimit(2).minimumScaleFactor(0.8)
                            Text(known ? c.role : (c.planet.map { "Found on \(PlanetInfo.name($0))" } ?? "")).font(AppFont.body(11))
                                .foregroundStyle(Theme.textFaint).multilineTextAlignment(.center).lineLimit(2)
                        }
                        .frame(maxWidth: .infinity)
                        .holo(padding: 10, tint: known ? Color(hex: c.accent) : nil)
                    }
                    .buttonStyle(.plain)
                }
            }
        }
    }
}

struct CharacterSheet: View {
    var character: Character
    @State private var voice = VoiceCrew()

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                PortraitView(code: character.code, size: 140).padding(.top, 24)
                Text(character.name).font(AppFont.display(26)).foregroundStyle(Theme.text).multilineTextAlignment(.center)
                Kicker(character.role, color: character.isBoss ? Theme.danger : Color(hex: character.accent))
                if let p = character.planet {
                    Label(PlanetInfo.name(p), systemImage: "globe.europe.africa.fill").font(AppFont.body(14)).foregroundStyle(PlanetInfo.color(p))
                }
                Text(character.bio).font(AppFont.body(16)).foregroundStyle(Theme.text).multilineTextAlignment(.center)
                Button { voice.say(character.quote, as: character, interrupt: true) } label: {
                    HStack(alignment: .top) {
                        Image(systemName: "quote.opening")
                        Text(character.quote).font(AppFont.body(16).italic()).multilineTextAlignment(.leading)
                        Spacer(minLength: 0)
                        Image(systemName: "speaker.wave.2.fill")
                    }
                    .foregroundStyle(Theme.text)
                    .holo(padding: 14, tint: Color(hex: character.accent))
                }
                .buttonStyle(.plain)
                .accessibilityHint("Plays the line aloud")
            }
            .padding(Theme.gutter)
        }
        .background(SpaceBackground())
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
        .onDisappear { voice.stop() }
    }
}

// MARK: badges

struct BadgeGrid: View {
    var game: GameState
    @Environment(AppModel.self) private var app
    @State private var selected: Achievement?

    var body: some View {
        let unlocked = game.achievements.filter { $0.unlockedAt != nil }.count
        VStack(alignment: .leading, spacing: 14) {
            HStack {
                StatTile(label: "Badges", value: "\(unlocked)/\(game.achievements.count)")
                StatTile(label: "Runs", value: "\(game.totals.runs)")
                StatTile(label: "Total", value: Fmt.dist(game.totals.km, app.units), unit: Fmt.unit(app.units))
            }
            .holo(hud: true)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 96), spacing: 12)], spacing: 14) {
                ForEach(game.achievements) { a in
                    Button { selected = a } label: {
                        VStack(spacing: 8) {
                            BadgeView(achievement: a, size: 62)
                            Text(a.name).font(AppFont.body(12, .semibold))
                                .foregroundStyle(a.unlockedAt == nil ? Theme.textFaint : Theme.text)
                                .multilineTextAlignment(.center).lineLimit(2)
                        }
                        .frame(maxWidth: .infinity)
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(a.name), \(a.unlockedAt == nil ? "locked" : "unlocked")")
                }
            }
        }
        .sheet(item: $selected) { a in
            VStack(spacing: 14) {
                BadgeView(achievement: a, size: 110).padding(.top, 30)
                Kicker(a.tier, color: Theme.tier(a.tier))
                Text(a.name).font(AppFont.display(24)).foregroundStyle(Theme.text)
                Text(a.desc).font(AppFont.body(16)).foregroundStyle(Theme.textDim).multilineTextAlignment(.center)
                Label("+\(a.xp) XP", systemImage: "star.fill").foregroundStyle(Theme.gold).font(AppFont.display(16))
                if let at = a.unlockedAt { Text("Unlocked \(Fmt.dateTime(at))").font(AppFont.body(13)).foregroundStyle(Theme.textFaint) }
                Spacer()
            }
            .padding(Theme.gutter)
            .frame(maxWidth: .infinity)
            .background(SpaceBackground())
            .presentationDetents([.medium])
        }
    }
}

// MARK: hangar

struct HangarView: View {
    var hangar: Hangar
    var onChange: (Hangar) -> Void
    @Environment(AppModel.self) private var app
    @State private var confirm: HangarItem?

    private let categories: [(String, String)] = [
        ("hull", "Hulls"), ("engine", "Engines"), ("paint", "Paint jobs"), ("droid", "BX-42 skins"), ("blade", "Blade colours"), ("title", "Titles"),
    ]

    var body: some View {
        let l = hangar.loadout
        VStack(alignment: .leading, spacing: 18) {
            VStack(spacing: 10) {
                ShipView(hull: l.hull, paint: l.paint, engine: l.engine, width: 260)
                HStack(spacing: 14) {
                    DroidView(skin: l.droid, size: 46)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(l.titleName).font(AppFont.display(16)).foregroundStyle(Theme.blade(l.blade))
                        Text(app.user?.displayName ?? "").font(AppFont.body(13)).foregroundStyle(Theme.textDim)
                    }
                    Spacer()
                    VStack(alignment: .trailing, spacing: 2) {
                        Kicker("Credits")
                        Label("\(hangar.credits.balance)", systemImage: "seal.fill").font(AppFont.display(22)).foregroundStyle(Theme.gold)
                    }
                }
            }
            .holo(hud: true)
            Text("Earn credits with every run (1 per 4 XP). Unlocking never affects your plan — it's just for style.")
                .font(AppFont.body(13)).foregroundStyle(Theme.textFaint)
            ForEach(categories, id: \.0) { cat, title in
                let items = hangar.items.filter { $0.category == cat }
                if !items.isEmpty {
                    SectionHeader(title)
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 12) {
                            ForEach(items) { item in itemCard(item) }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
        .confirmationDialog(confirm.map { "Unlock \($0.name) for \($0.cost) credits?" } ?? "", isPresented: Binding(get: { confirm != nil }, set: { if !$0 { confirm = nil } }),
                            titleVisibility: .visible, presenting: confirm) { item in
            Button("Unlock & equip") { Task { await purchase(item) } }
        }
    }

    private func itemCard(_ item: HangarItem) -> some View {
        let l = hangar.loadout
        return VStack(spacing: 8) {
            ZStack {
                switch item.category {
                case "hull": ShipView(hull: item.value, paint: l.paint, engine: l.engine, width: 110)
                case "engine": ShipView(hull: l.hull, paint: l.paint, engine: item.value, width: 110)
                case "paint": ShipView(hull: l.hull, paint: item.value, engine: l.engine, width: 110)
                case "droid": DroidView(skin: item.value, size: 70, animated: false)
                case "blade": Capsule().fill(Theme.blade(item.value)).frame(width: 90, height: 10).shadow(color: Theme.blade(item.value), radius: 8)
                default: Image(systemName: "rosette").font(.system(size: 34)).foregroundStyle(Theme.gold)
                }
            }
            .frame(width: 120, height: 80)
            .opacity(item.lockedReason != nil && !item.owned ? 0.5 : 1)
            Text(item.name).font(AppFont.body(13, .semibold)).foregroundStyle(Theme.text).lineLimit(2).multilineTextAlignment(.center)
                .frame(height: 34)
            if item.equipped {
                Chip(text: "Equipped", color: Theme.ok, icon: "checkmark")
            } else if item.owned {
                AsyncButton { await equip(item) } label: { Text("Equip") }.buttonStyle(.bladeSecondary).controlSize(.small)
            } else if let reason = item.lockedReason {
                Text(reason).font(AppFont.body(11)).foregroundStyle(Theme.textFaint).multilineTextAlignment(.center).lineLimit(3)
            } else {
                Button { confirm = item } label: { Label("\(item.cost)", systemImage: "seal.fill") }
                    .buttonStyle(.bladeGold)
                    .disabled(item.cost > hangar.credits.balance)
            }
        }
        .frame(width: 140)
        .holo(padding: 10, tint: item.equipped ? Theme.ok : nil)
    }

    private func purchase(_ item: HangarItem) async {
        do {
            let h: Hangar = try await app.api.post("/hangar/purchase", ["code": item.code])
            let equipped: Hangar = (try? await app.api.post("/hangar/equip", ["code": item.code])) ?? h
            onChange(equipped)
            UINotificationFeedbackGenerator().notificationOccurred(.success)
            app.show("\(item.name) unlocked!")
            await app.didChangeData()
        } catch { app.handle(error) }
    }

    private func equip(_ item: HangarItem) async {
        do {
            let h: Hangar = try await app.api.post("/hangar/equip", ["code": item.code])
            onChange(h)
            UIImpactFeedbackGenerator(style: .light).impactOccurred()
            await app.didChangeData()
        } catch { app.handle(error) }
    }
}
