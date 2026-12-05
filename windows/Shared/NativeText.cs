using System.Globalization;
using System.Text.Json;

internal static class NativeText
{
    static readonly Dictionary<string, Dictionary<string, string>> Rows = Load();
    static Dictionary<string, Dictionary<string, string>> Load()
    {
        using var stream = typeof(NativeText).Assembly.GetManifestResourceStream("KidOnTrack.NativeText.json")
            ?? throw new InvalidOperationException("Native localization resource missing");
        return JsonSerializer.Deserialize<Dictionary<string, Dictionary<string, string>>>(stream)
            ?? throw new InvalidOperationException("Native localization resource invalid");
    }
    internal static IEnumerable<string> Keys => Rows.Keys;
    internal static string GetFor(string key, string language) =>
        Rows[key].TryGetValue(language, out var value) && !string.IsNullOrWhiteSpace(value) ? value : Rows[key]["en"];
    internal static string Get(string key) => GetFor(key, CultureInfo.CurrentUICulture.TwoLetterISOLanguageName);
    internal static string Format(string key, params object[] values) => string.Format(CultureInfo.CurrentUICulture, Get(key), values);
}
