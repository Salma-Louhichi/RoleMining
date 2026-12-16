using RoleMiner.Api.Dtos;

namespace RoleMiner.UnitTests;

public class PagingTests
{
    [Theory]
    [InlineData(0, 10, 0)]
    [InlineData(1, 10, 1)]
    [InlineData(10, 10, 1)]
    [InlineData(11, 10, 2)]
    public void Total_pages_rounds_up(int total, int pageSize, int expected) =>
        Assert.Equal(expected, new PagedResult<int>([], 1, pageSize, total).TotalPages);
}
