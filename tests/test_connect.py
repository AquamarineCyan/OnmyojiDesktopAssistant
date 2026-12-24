import httpx

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36"
}

MIRROR_URLS = [
    "https://gh-proxy.com/",
    "https://ghfast.top/",
    "https://gh.nxnow.top/",
    "https://free.cn.eu.org/",
]


def test_api_url():
    api_url = "https://api.github.com/repos/AquamarineCyan/OnmyojiDesktopAssistant/releases/latest"
    try:
        r = httpx.get(api_url, headers=headers, timeout=10)
    except httpx.RequestError as e:
        raise AssertionError(f"API request failed: {e}") from e

    latency = r.elapsed.total_seconds() * 1000
    print(f"API URL request latency: {latency:.2f} ms, status_code: {r.status_code}")
    assert r.status_code == 200, f"Expected status code 200, got {r.status_code}"


def test_mirror_urls_available():
    """逐个探测镜像站，至少一个可用即通过，避免单个站点异常阻断构建"""
    available = []
    for url in MIRROR_URLS:
        try:
            r = httpx.get(url, headers=headers, timeout=10, follow_redirects=True)
        except httpx.RequestError as e:
            print(f"Mirror site {url} request failed: {e}")
            continue

        latency = r.elapsed.total_seconds() * 1000
        print(f"Mirror site {url} latency: {latency:.2f} ms, status_code: {r.status_code}")
        if r.status_code == 200:
            available.append(url)

    print(f"Available mirror sites: {available}")
    assert available, "所有镜像站均不可用"
