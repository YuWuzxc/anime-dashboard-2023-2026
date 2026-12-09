$ErrorActionPreference = 'Stop'
$base = 'C:\Users\ZhuanZ（无密码）\Doubao\chats\2026-12-09\new-chat\番剧数据可视化'
$raw  = Join-Path $base 'data\raw'
New-Item -ItemType Directory -Force -Path $raw | Out-Null

$fields = 'id idMal title{romaji english native} synonyms season seasonYear format status episodes duration startDate{year month day} endDate{year month day} averageScore meanScore popularity favourites genres studios(isMain:true){nodes{id name}} source isAdult countryOfOrigin'
$seasons = @('WINTER','SPRING','SUMMER','FALL')
$years = @(2023,2024,2025,2026)
$total = 0

foreach ($y in $years) {
  foreach ($s in $seasons) {
    $page = 1
    while ($true) {
      $q = '{"query":"query{Page(page:' + $page + ',perPage:50){pageInfo{lastPage hasNextPage} media(type:ANIME,season:' + $s + ',seasonYear:' + $y + ',format_in:[TV],sort:START_DATE){' + $fields + '}}}"}'
      $ok = $false
      for ($try = 1; $try -le 3; $try++) {
        try {
          $r = Invoke-WebRequest -Uri 'https://graphql.anilist.co' -Method POST -Body $q -ContentType 'application/json' -TimeoutSec 60 -UseBasicParsing
          $ok = $true; break
        } catch { Start-Sleep -Seconds (3 * $try) }
      }
      if (-not $ok) { "FAIL $y $s p$page"; break }
      $obj = $r.Content | ConvertFrom-Json
      $file = Join-Path $raw ("{0}_{1}_p{2}.json" -f $y, $s, $page)
      [IO.File]::WriteAllText($file, $r.Content, [Text.UTF8Encoding]::new($false))
      $n = $obj.data.Page.media.Count
      $total += $n
      "{0} {1} p{2} +{3} total={4}" -f $y, $s, $page, $n, $total
      if (-not $obj.data.Page.pageInfo.hasNextPage) { break }
      $page++
      Start-Sleep -Milliseconds 700
    }
    Start-Sleep -Milliseconds 400
  }
}
"ALL DONE total=$total files=$((Get-ChildItem $raw).Count)"