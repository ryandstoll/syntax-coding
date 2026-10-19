import SwiftUI
import EighthClimeDesign
struct ContentView:View {
    @EnvironmentObject var store:AppStore
    var body:some View {
        NavigationSplitView {
            DesktopSidebar().navigationSplitViewColumnWidth(min:220,ideal:248,max:320)
        } detail: {
            Group {
                switch store.route {
                case .results:ResultsView()
                case .transcripts:TranscriptsView(project:nil)
                case .runs:RunsView(queue:false)
                case .queue:RunsView(queue:true)
                case .studio:StudioView()
                case .people:ResearchView()
                case .experiments:ExperimentsView()
                case .projects:EmptyPage(title:"Choose a project",message:"Select a project in the sidebar to view its transcripts, people, and research records.",icon:"folder")
                case .project(let id):ProjectView(id:id).id(id)
                }
            }.id(store.libraryGeneration).frame(maxWidth:.infinity,maxHeight:.infinity).background(EighthClimeTheme.canvas).disabled(store.managingLibrary || store.installingUpdate)
                .safeAreaInset(edge:.top,spacing:0) { developmentBanner }
        }
        .navigationTitle(windowTitle)
        .navigationSubtitle(windowSubtitle)
        .toolbar {
            ToolbarItemGroup(placement:.primaryAction) {
                if store.busy { ProgressView().controlSize(.small) }
                if showsCodingActions {
                    Button("Import…") { store.importFiles() }.help("Import transcripts")
                    Button("New coding run…") { store.newRun() }.buttonStyle(EighthClimeButtonStyle(.primary))
                }
            }.eighthClimeToolbar
        }
        .toolbarBackground(EighthClimeTheme.canvas,for:.windowToolbar)
        .toolbarBackground(.visible,for:.windowToolbar)
        .safeAreaInset(edge:.top,spacing:0) { EighthClimeRule() }
        .sheet(item:$store.sheet,onDismiss:{ if store.pendingImportSetup { store.pendingImportSetup=false;Task { try? await Task.sleep(nanoseconds:250_000_000);store.importFiles() } } else if store.pendingRunSetup { store.pendingRunSetup=false;Task { try? await Task.sleep(nanoseconds:250_000_000);store.newRun(store.initialPreparations) } } }) { item in
            Group { switch item.kind {
            case .record(let kind,let row):
                if ["people","organizations"].contains(kind) { ResearchProfileEditor(kind:kind,record:row) }
                else if ["affiliations","project_people","project_organizations"].contains(kind) { RelationshipEditor(kind:kind,record:row) }
                else { RecordEditor(kind:kind,record:row) }
            case .researchField(let projectID,let row):ResearchFieldEditor(projectID:projectID,record:row)
            case .importing:ImportWizard()
            case .run:RunSetup()
            case .codebook(let row):CodebookEditor(source:row)
            case .manual(let detail):ManualEditor(detail:detail)
            case .export:Text("Use Export from Coding Results.").padding(24)
            } }.modifier(EighthClimeInterface())
        }
        .alert("Syntax",isPresented:Binding(get:{store.error != nil},set:{if !$0 { store.error=nil }})) { Button("OK") { store.error=nil } } message:{Text(store.error ?? "")}
        .overlay(alignment:.bottom) {
            if let message=store.notice { HStack { Text(message);Button("Dismiss") { store.notice=nil }.buttonStyle(.plain) }.padding(12).background(.regularMaterial,in:RoundedRectangle(cornerRadius:8)).padding(18) }
        }
    }
    @ViewBuilder private var developmentBanner:some View {
        if !AppEnvironment.current.isProduction {
            VStack(spacing:0) {
                HStack { Text(AppEnvironment.current.label).bold();Text(AppEnvironment.current.simulated ? "Fictional workspace · Simulated coding · No model called":"Separate development connection · Real coding enabled");Spacer()
                    if AppEnvironment.current.simulated {
                        Menu("Simulation") {
                            ForEach(["normal","slow","request_failure","invalid_response"],id:\.self) { scenario in
                                Button(scenario.replacingOccurrences(of:"_",with:" ").capitalized) { store.perform { _=try await store.call("development_scenario",["scenario":scenario]);store.notice="Simulation: "+scenario.replacingOccurrences(of:"_",with:" ") } }
                            }
                        }
                    }
                }.font(EighthClimeType.caption).padding(.horizontal,20).padding(.vertical,8).background(EighthClimeTheme.panel)
                EighthClimeRule()
            }
        }
    }
    private var windowTitle:String {
        if case .project(let id)=store.route { return store.projects.first{$0.id==id}?.title ?? "Project" }
        return store.route.title
    }
    private var windowSubtitle:String {
        switch store.route {
        case .project:return "Project"
        case .people:return "Across all projects"
        default:return store.libraryName+" · "+store.cloud.libraryLabel
        }
    }
    private var showsCodingActions:Bool {
        switch store.route { case .transcripts,.runs,.queue:return true;default:return false }
    }

}
