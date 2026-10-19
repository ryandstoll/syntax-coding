import SwiftUI

public enum EighthClimeControlSize {
    case regular, compact
    public var height: CGFloat { self == .regular ? 30 : 28 }
    public var horizontalInset: CGFloat { self == .regular ? 16 : 14 }
}

public struct EighthClimeButtonStyle: ButtonStyle {
    public enum Kind { case primary, secondary }
    private let kind: Kind
    private let size: EighthClimeControlSize
    @Environment(\.isEnabled) private var enabled
    @Environment(\.isFocused) private var focused
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var hovered = false
    public init(_ kind: Kind = .secondary, size: EighthClimeControlSize = .regular) { self.kind = kind; self.size = size }
    public func makeBody(configuration: Configuration) -> some View {
        let inverted = enabled && kind == .secondary && (hovered || configuration.isPressed)
        configuration.label
            .font(EighthClimeType.label(13))
            .foregroundStyle(!enabled ? EighthClimeTheme.secondary : kind == .primary ? Color.black : EighthClimeTheme.ink)
            .padding(.horizontal, size.horizontalInset).frame(minHeight: size.height)
            .background(fill(inverted: inverted, pressed: configuration.isPressed), in: Capsule())
            .overlay(Capsule().strokeBorder(EighthClimeTheme.ink.opacity(enabled ? 1 : 0.18), lineWidth: kind == .primary ? 0 : focused ? 2 : 1))
            .contentShape(Capsule())
            .onHover { hovered = $0 }
            .animation(reduceMotion ? nil : .easeInOut(duration: 0.15), value: hovered)
    }
    private func fill(inverted: Bool, pressed: Bool) -> Color {
        guard enabled else { return EighthClimeTheme.ink.opacity(0.04) }
        if kind == .primary { return EighthClimeTheme.accent.opacity(pressed ? 0.8 : hovered ? 0.9 : 1) }
        return inverted ? EighthClimeTheme.quiet : .clear
    }
}

public struct EighthClimeIconButtonStyle: ButtonStyle {
    private let size: EighthClimeControlSize
    private let selected: Bool
    @Environment(\.isEnabled) private var enabled
    @State private var hovered = false
    public init(size: EighthClimeControlSize = .regular, selected: Bool = false) { self.size = size; self.selected = selected }
    public func makeBody(configuration: Configuration) -> some View {
        let inverted = enabled && (hovered || configuration.isPressed)
        configuration.label.font(.system(size: 14, weight: .regular))
            .foregroundStyle(!enabled ? EighthClimeTheme.secondary : selected ? EighthClimeTheme.onSelection : EighthClimeTheme.ink)
            .frame(width: size == .regular ? 32 : 26, height: size == .regular ? 32 : 26)
            .background(inverted ? EighthClimeTheme.quiet : .clear, in: Circle())
            .focusEffectDisabled(false)
            .contentShape(Circle()).onHover { hovered = $0 }
    }
}

/// Owns the border and hover state for menu labels and split controls.
public struct EighthClimeControlOutline: ViewModifier {
    private let size: EighthClimeControlSize
    private let circular: Bool
    @Environment(\.isEnabled) private var enabled
    @State private var hovered = false
    public init(size: EighthClimeControlSize = .regular, circular: Bool = false) { self.size = size; self.circular = circular }
    public func body(content: Content) -> some View {
        content.font(EighthClimeType.label(13))
            .foregroundStyle(!enabled ? EighthClimeTheme.secondary : EighthClimeTheme.ink)
            .frame(minWidth: circular ? 26 : nil, minHeight: size.height)
            .background(hovered && enabled ? EighthClimeTheme.quiet : .clear, in: Capsule())
            .overlay(Capsule().strokeBorder(EighthClimeTheme.ink.opacity(circular ? 0 : enabled ? 1 : 0.18), lineWidth: 1))
            .contentShape(Capsule()).onHover { hovered = $0 }
    }
}

public struct EighthClimeFieldStyle: TextFieldStyle {
    public init() {}
    public func _body(configuration: TextField<Self._Label>) -> some View { EighthClimeField(configuration: configuration) }
}
private struct EighthClimeField<Content: View>: View {
    let configuration: Content
    @Environment(\.isEnabled) private var enabled
    @Environment(\.isFocused) private var focused
    var body: some View {
        configuration.labelsHidden().textFieldStyle(.plain).font(EighthClimeType.body(13))
            .padding(.horizontal, 12).padding(.vertical, 5).frame(minHeight: 28)
            .overlay(Capsule().strokeBorder(EighthClimeTheme.ink.opacity(enabled ? focused ? 1 : 0.6 : 0.18), lineWidth: focused ? 2 : 1))
    }
}

public struct EighthClimeGroupBoxStyle: GroupBoxStyle {
    public init() {}
    public func makeBody(configuration: Configuration) -> some View {
        VStack(alignment: .leading, spacing: 12) {
            configuration.label.font(EighthClimeType.label())
            configuration.content
            EighthClimeRule()
        }.frame(maxWidth: .infinity, alignment: .leading)
    }
}

public struct EighthClimeInterface: ViewModifier {
    private let size: EighthClimeControlSize
    public init(size: EighthClimeControlSize = .regular) { self.size = size }
    public func body(content: Content) -> some View {
        // Let native lists resolve their selected and inactive text colors.
        content.font(EighthClimeType.body(13)).tint(EighthClimeTheme.ink)
            .buttonStyle(EighthClimeButtonStyle(.secondary, size: size))
            .textFieldStyle(EighthClimeFieldStyle()).groupBoxStyle(EighthClimeGroupBoxStyle())
    }
}

public struct EighthClimeSegmentedControl: View {
    private let values: [String]
    @Binding private var selection: String
    private let label: String
    public init(_ label: String, values: [String], selection: Binding<String>) { self.label = label; self.values = values; self._selection = selection }
    public var body: some View {
        HStack(spacing: 2) {
            ForEach(values, id: \.self) { value in
                Button { selection = value } label: {
                    Text(value).font(EighthClimeType.label(13)).frame(maxWidth: .infinity).frame(height: 26)
                        .foregroundStyle(selection == value ? EighthClimeTheme.canvas : EighthClimeTheme.ink)
                        .background(selection == value ? EighthClimeTheme.ink : .clear, in: Capsule()).contentShape(Capsule())
                }.buttonStyle(.plain).accessibilityValue(selection == value ? "Selected" : "Not selected")
            }
        }.padding(3).background(EighthClimeTheme.quiet, in: Capsule())
            .accessibilityElement(children: .contain).accessibilityLabel(label)
            .onMoveCommand { direction in
                guard let index = values.firstIndex(of: selection) else { return }
                if direction == .left { selection = values[max(0, index - 1)] }
                if direction == .right { selection = values[min(values.count - 1, index + 1)] }
            }
    }
}

public struct EighthClimeLabeledField: View {
    let title: String
    @Binding var text: String
    var prompt: String?
    public init(_ title: String, text: Binding<String>, prompt: String? = nil) { self.title = title; self._text = text; self.prompt = prompt }
    public var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title).font(EighthClimeType.label(13))
            TextField(title, text: $text, prompt: prompt.map { Text($0) }).textFieldStyle(EighthClimeFieldStyle()).accessibilityLabel(title)
        }
    }
}
