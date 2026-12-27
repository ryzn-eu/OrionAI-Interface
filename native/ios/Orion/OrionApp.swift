import SwiftUI
import Foundation

@main
struct OrionApp: App {
    var body: some Scene {
        WindowGroup { Conversation().preferredColorScheme(.dark) }
    }
}

private struct Turn: Identifiable {
    let id = UUID()
    let sender: String
    let text: String
}

private struct Conversation: View {
    private static let endpoint = URL(string: "https://orionai-interface.dev-ryzn.workers.dev/api/")!
    private let models = ["Flash","Advance","Pime","Magicants","Infinity"]
    private let keys = ["fast","smart","advance","mostro","infinity"]
    @State private var selected = 0
    @State private var input = ""
    @State private var turns: [Turn] = []
    @State private var working = false
    @State private var failure: String?
    @AppStorage("language") private var language = ""
    private static let labels: [String:String] = {
        guard let url = Bundle.main.url(forResource: "labels", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let table = try? JSONDecoder().decode([String:String].self, from: data)
        else { return [:] }
        return table
    }()
    private func label(_ index: Int, _ fallback: String) -> String {
        let base = String(language.prefix(while: { $0 != "-" }))
        let list = (Self.labels[base] ?? Self.labels["en"] ?? "").components(separatedBy: "|")
        return list.indices.contains(index) ? list[index] : fallback
    }
    var body: some View {
        NavigationStack {
            VStack(spacing: 12) {
                HStack {
                    Picker("Orion", selection: $selected) {
                        ForEach(models.indices, id: \.self) { i in Text("Orion " + models[i]).tag(i) }
                    }
                    Spacer()
                    Image(systemName: "globe")
                    TextField("ISO", text: $language)
                        .textInputAutocapitalization(.never).autocorrectionDisabled().frame(width: 76)
                }.disabled(working)
                ScrollViewReader { reader in
                    ScrollView {
                        LazyVStack(alignment: .leading, spacing: 14) {
                            ForEach(turns) { item in
                                Text(verbatim: item.text)
                                    .textSelection(.enabled).padding(14)
                                    .background(item.sender == "user" ? Color.purple.opacity(0.35) : Color.white.opacity(0.08), in: RoundedRectangle(cornerRadius: 16))
                                    .frame(maxWidth: .infinity, alignment: item.sender == "user" ? .trailing : .leading).id(item.id)
                            }
                            if working { ProgressView() }
                            if let failure { Text(failure).foregroundStyle(.orange) }
                        }
                    }.onChange(of: turns.count) { _ in
                        if let last = turns.last { reader.scrollTo(last.id, anchor: .bottom) }
                    }
                }
                HStack(alignment: .bottom) {
                    TextField(label(17,"Ask Orion…"), text: $input, axis: .vertical)
                        .lineLimit(1...6).textFieldStyle(.roundedBorder)
                    Button { Task { await send() } } label: {
                        Image(systemName: "arrow.up.circle.fill").font(.title)
                    }.accessibilityLabel(label(19,"Send"))
                        .disabled(working || input.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || language.isEmpty || input.utf16.count > 31000)
                }
            }.padding().background(Color(red: 0.06, green: 0.065, blue: 0.11))
            .navigationTitle("Orion AI").navigationBarTitleDisplayMode(.inline)
            .toolbar {
                Button { turns.removeAll(); failure = nil; input = "" } label: {
                    Image(systemName:"square.and.pencil")
                }.accessibilityLabel(label(0,"New chat")).disabled(working)
            }
        }.tint(.purple).task { await detect() }
    }

    @MainActor private func detect() async {
        guard language.isEmpty else { return }
        let local = Locale.current.language.languageCode?.identifier ?? "en"
        var options: [String] = []
        if let (bytes, _) = try? await URLSession.shared.data(from: Self.endpoint.appendingPathComponent("locale")),
           let response = try? JSONDecoder().decode([String:[String]].self, from: bytes) {
            options = response["languages"] ?? []
        }
        if language.isEmpty { language = options.first(where: { $0 == local || $0.hasPrefix(local + "-") }) ?? options.first ?? local }
    }

    @MainActor private func send() async {
        guard !working else { return }
        working = true
        defer { working = false }
        let prompt = input
        input = ""
        failure = nil
        turns.append(Turn(sender: "user", text: prompt))
        var request = URLRequest(url: Self.endpoint.appendingPathComponent("generate"))
        request.httpMethod = "POST"
        request.timeoutInterval = 240
        request.setValue("application/json",forHTTPHeaderField: "Content-Type")
        var rows: [[String:String]] = []
        var budget = 31000
        for item in turns.suffix(60).reversed() {
            budget -= item.text.utf16.count
            if budget < 0 { break }
            rows.insert(["sender":item.sender,"text":item.text], at:0)
        }
        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: ["key":keys[selected],"mode":"chat","language":language,"history":rows] as [String:Any])
            let (data, response) = try await URLSession.shared.data(for:request)
            guard (response as? HTTPURLResponse)?.statusCode == 200 else { throw URLError(.badServerResponse) }
            struct Reply: Decodable { let text: String }
            let answer = try JSONDecoder().decode(Reply.self, from:data)
            turns.append(Turn(sender:"ai", text:answer.text))
        } catch {
            turns.removeLast()
            if input.isEmpty { input = prompt }
            failure = error.localizedDescription
        }
    }
}
