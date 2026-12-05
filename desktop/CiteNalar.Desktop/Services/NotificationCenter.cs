namespace CiteNalar.Desktop.Services;

/// <summary>
/// Notifikasi lokal sesi ini saja (tidak dikirim ke mana pun, tidak disimpan): job selesai, engine gagal.
/// </summary>
public sealed class NotificationCenter
{
    private const int Max = 50;
    private readonly List<AppNotification> _items = [];
    private readonly Lock _lock = new();

    public event Action? Changed;

    public IReadOnlyList<AppNotification> Items
    {
        get { lock (_lock) { return [.. _items]; } }
    }

    public int Unread
    {
        get { lock (_lock) { return _items.Count(n => !n.Read); } }
    }

    public void Add(string title, string? detail = null, string? href = null, NotificationKind kind = NotificationKind.Info)
    {
        lock (_lock)
        {
            _items.Insert(0, new AppNotification(Guid.NewGuid(), title, detail, href, kind, DateTimeOffset.Now));
            if (_items.Count > Max) { _items.RemoveAt(_items.Count - 1); }
        }
        Changed?.Invoke();
    }

    public void MarkAllRead()
    {
        lock (_lock)
        {
            for (var i = 0; i < _items.Count; i++) { _items[i] = _items[i] with { Read = true }; }
        }
        Changed?.Invoke();
    }

    public void Clear()
    {
        lock (_lock) { _items.Clear(); }
        Changed?.Invoke();
    }
}

public enum NotificationKind { Info, Success, Warning, Error }

public sealed record AppNotification(Guid Id, string Title, string? Detail, string? Href, NotificationKind Kind, DateTimeOffset At)
{
    public bool Read { get; init; }
}
