import SwiftUI

/// Choose a Spotify playlist (or album) per mission type, plus a power song.
struct SoundtrackView: View {
    @Environment(AppModel.self) private var app
    @State private var status: SpotifyStatus?
    @State private var picking: SoundtrackSlot?

    var body: some View {
        ScrollView {
            if let s = status {
                VStack(alignment: .leading, spacing: 12) {
                    Text("The right playlist starts when you ignite a mission.").font(AppFont.body(15)).foregroundStyle(Theme.textDim)
                    ForEach(SoundtrackSlot.allCases) { slot in slotCard(slot, s) }
                    VStack(spacing: 0) {
                        Toggle("Autoplay when a run starts", isOn: Binding(get: { s.settings.autoplay }, set: { v in update { $0.autoplay = v } }))
                            .padding(.vertical, 6)
                        Divider().overlay(Theme.line)
                        Toggle("Shuffle", isOn: Binding(get: { s.settings.shuffle }, set: { v in update { $0.shuffle = v } }))
                            .padding(.vertical, 6)
                    }
                    .font(AppFont.body(16, .medium))
                    .holo(padding: 14)
                }
                .padding(Theme.gutter)
            } else {
                LoadingView()
            }
        }
        .screen("Mission soundtracks")
        .task { status = try? await SpotifyAPI.status() }
        .sheet(item: $picking) { slot in
            NavigationStack {
                SpotifyPicker(slot: slot) { item in
                    update { $0[slot] = item }
                    picking = nil
                }
            }
        }
    }

    private func slotCard(_ slot: SoundtrackSlot, _ s: SpotifyStatus) -> some View {
        HStack(spacing: 12) {
            artwork(s.settings[slot]?.image)
            VStack(alignment: .leading, spacing: 3) {
                Kicker(slot.title)
                Text(s.settings[slot]?.name ?? slot.hint).font(AppFont.body(15, s.settings[slot] == nil ? .regular : .semibold))
                    .foregroundStyle(s.settings[slot] == nil ? Theme.textDim : Theme.text).lineLimit(2)
            }
            Spacer()
            if s.settings[slot] != nil {
                Button { update { $0[slot] = nil } } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Theme.textFaint) }
                    .accessibilityLabel("Clear \(slot.title)")
            }
            Button("Choose") { picking = slot }.font(AppFont.body(14, .semibold))
        }
        .holo(padding: 12)
    }

    private func update(_ change: (inout SoundtrackSettings) -> Void) {
        guard var settings = status?.settings else { return }
        change(&settings)
        status?.settings = settings
        Task {
            do { status = try await SpotifyAPI.save(settings) } catch { app.handle(error) }
        }
    }
}

func artwork(_ image: String?) -> some View {
    Group {
        if let image, let url = URL(string: image), url.scheme == "https" {
            AsyncImage(url: url) { $0.resizable().scaledToFill() } placeholder: { Color.white.opacity(0.05) }
        } else {
            ZStack { Color.white.opacity(0.05); Image(systemName: "music.note.list").foregroundStyle(Theme.textDim) }
        }
    }
    .frame(width: 52, height: 52)
    .clipShape(RoundedRectangle(cornerRadius: 8))
}

struct SpotifyPicker: View {
    var slot: SoundtrackSlot
    var onPick: (SpotifyItem) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var query = ""
    @State private var playlists: [SpotifyItem]?
    @State private var results: [SpotifyItem] = []
    @State private var error: String?

    var body: some View {
        List {
            if let error { Text(error).foregroundStyle(Theme.danger) }
            let items = query.count >= 2 ? results : (playlists ?? [])
            if playlists == nil && query.count < 2 && error == nil { ProgressView() }
            ForEach(items) { item in
                Button { onPick(item) } label: {
                    HStack(spacing: 12) {
                        artwork(item.image)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(item.name).font(AppFont.body(15, .semibold)).foregroundStyle(Theme.text)
                            if let sub = item.subtitle { Text(sub).font(AppFont.body(12)).foregroundStyle(Theme.textDim) }
                        }
                    }
                }
                .listRowBackground(Theme.panel)
            }
        }
        .searchable(text: $query, prompt: slot == .power ? "Search Spotify for a track" : "Search Spotify")
        .task(id: query) {
            guard query.count >= 2 else { return }
            try? await Task.sleep(for: .milliseconds(350))
            if Task.isCancelled { return }
            do { results = try await SpotifyAPI.search(query) } catch { self.error = error.localizedDescription }
        }
        .task {
            do { playlists = try await SpotifyAPI.playlists() } catch { self.error = error.localizedDescription }
        }
        .screen(slot.title)
        .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
    }
}
