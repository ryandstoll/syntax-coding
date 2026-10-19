import SwiftUI
import EighthClimeDesign

struct DesktopSidebar: View {
    @EnvironmentObject private var store: AppStore
    @Environment(\.openSettings) private var openSettings
    @FocusState private var focused: Bool
    private let primary: [(Destination, String)] = [(.results,"tablecells"),(.transcripts,"doc.text"),(.runs,"clock.arrow.circlepath"),(.queue,"list.bullet.rectangle")]
    private let tools: [(Destination, String)] = [(.experiments,"line.3.horizontal.decrease"),(.studio,"books.vertical"),(.people,"person.2")]
    private var routes: [Destination] { primary.map(\.0) + tools.map(\.0) + store.projects.map { .project($0.id) } }
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            LibrarySelector().padding(.horizontal,18).padding(.top,10).padding(.bottom,20)
            GeometryReader { viewport in
            ScrollView {
                VStack(alignment: .leading, spacing: 4) {
                    ForEach(primary, id: \.0) { route, icon in row(route.title, icon: icon, route: route) }
                    section("Tools")
                    ForEach(tools, id: \.0) { route, icon in row(route.title, icon: icon, route: route) }
                    section("Projects")
                    ForEach(store.projects) { project in row(project.title, icon: "folder", route: .project(project.id)) }
                    if store.projects.isEmpty { Text("No projects yet").font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).padding(.horizontal, 12).padding(.vertical, 6) }
                }.padding(.horizontal, 10)
                    .frame(maxWidth: .infinity, minHeight: viewport.size.height, alignment: .topLeading)
                    .background {
                        Color.clear.contentShape(Rectangle()).onTapGesture {
                            if case .project = store.route { store.route = .projects }
                            focused = true
                        }
                    }
            }
            }
            Spacer(minLength: 8)
            HStack {
                Button { store.sheet = AppSheet(kind: .record("projects", nil)) } label: { ClimeLabel("New project…", icon: "folder.badge.plus") }.buttonStyle(.plain)
                Spacer()
                Button("Settings", ecIcon: "gearshape") { openSettings() }.labelStyle(.iconOnly).buttonStyle(EighthClimeIconButtonStyle(size: .compact)).help("Settings (⌘,)")
            }.padding(16)
        }.foregroundStyle(EighthClimeTheme.ink).background(EighthClimeTheme.sidebar)
            .overlay(alignment: .trailing) { Rectangle().fill(EighthClimeTheme.line).frame(width: 1).accessibilityHidden(true) }
            .focusable().focused($focused).focusEffectDisabled()
            .onKeyPress(.upArrow) { move(-1); return .handled }
            .onKeyPress(.downArrow) { move(1); return .handled }
    }
    private func row(_ title: String, icon: String, route: Destination) -> some View {
        DesktopNavigationRow(selected: store.route == route) {
            store.route = route; focused = true
        } content: {
            HStack(spacing: 10) { ClimeIcon(icon, size: 16); Text(title).font(EighthClimeType.body(13)).lineLimit(1); Spacer(minLength: 2) }
        }.help(title)
    }
    private func section(_ title: String) -> some View {
        Text(title).font(EighthClimeType.caption).foregroundStyle(EighthClimeTheme.secondary).padding(.leading, 12).padding(.top, 20).padding(.bottom, 6)
    }
    private func move(_ delta: Int) {
        if store.route == .projects {
            if delta > 0,let first=store.projects.first { store.route = .project(first.id) }
            else if delta < 0 { store.route = .people }
            return
        }
        guard let index = routes.firstIndex(of: store.route), routes.indices.contains(index + delta) else { return }
        store.route = routes[index + delta]
    }
}
