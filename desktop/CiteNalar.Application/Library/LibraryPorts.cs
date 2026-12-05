using CiteNalar.Domain.Library;

namespace CiteNalar.Application.Library;

public interface ILibraryStore
{
    Task<IReadOnlyList<LibraryItem>> ListAsync(Guid projectId, CancellationToken ct = default);
    Task AddAsync(LibraryItem item, CancellationToken ct = default);
    Task UpdateAsync(LibraryItem item, CancellationToken ct = default);
    Task DeleteAsync(Guid id, CancellationToken ct = default);
}
