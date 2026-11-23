# 本番のゲストを Mamela の管理下に移す計画

一般的な進め方と安全の約束は、Mamela の [docs/design/adopting-existing-machines.md](https://github.com/ieyoukan/mamela/blob/main/docs/design/adopting-existing-machines.md) にあります。この文書には、このクラスタに固有のこと（どのゲストを、どの順で移すか）を書きます。

前提:

- Terraform（TF Cloud の workspace `home-infra`）の state は古く、使っていません。ゲストは Terraform に管理されていないものとして扱います。移す前に、その workspace が apply しないこと（自動の apply が止まっていること）を確かめます。
- 検証環境の境界（mochi、pool `mamela-lab`、VMID 7000〜7099）の外には、読む以外のことをしていません。本番のゲストを境界に入れるのは、ゲストごとに人が決めます（境界に名指しで足す、Token の ACL を足す）。

## ゲスト（2026-11-22 に読んだもの）

| VMID | 種類 | ノード | 名前 | 役割 | 危険 |
|---|---|---|---|---|---|
| 104 | LXC | aduki | （止まっている） | 不明 | 小 |
| 107 | LXC | aduki | cdrom | | 小 |
| 102 | LXC | aduki | nginx | Web | 中（公開しているサービス） |
| 106 | LXC | monaka | storage | ファイル | 中（データ） |
| 211 | VM | monaka | k3s の worker（minecraft） | k3s | 中 |
| 201〜203 | VM | aduki、anko、monaka | k3s-server-1〜3 | k3s の control plane（embedded etcd、HA） | 大（クラスタ全体） |
| 100 | LXC | anko | infra-runner | Terraform の CI | 大（CI） |
| 301 | LXC | aduki | adguard-home | LAN の DNS | 大（名前解決が止まる） |
| 101 | LXC | anko | tunnel | SSH の経路 | 大（締め出し） |
| 105 | VM | | HAOS | Home Assistant（community-scripts で入れた） | 対象外（アプライアンス。mamelet を入れない） |
| 103 | VM | | truenas（止まっている） | | 対象外（アプライアンス） |

## 順番

上の表の上から進めます。1 台ごとに、Mamela の文書の「ゲスト 1 台の進め方」（準備、見る、引き継ぐ、中を見る、任せる）を最後まで終えてから、次へ進みます。

| 段 | ゲスト | 待つもの（Mamela で作るもの） |
|---|---|---|
| 1 | 104、107 | 境界に名指しで足す（6）。中を見るには enroll（7） |
| 2 | 102、106 | 同上 |
| 3 | 211 | ProxmoxVM の、宣言の VMID による引き継ぎ（8） |
| 4 | 201〜203（1 台ずつ） | NodeK3s の HA と引き継ぎ（9） |
| 5 | 100、301、101 | 確認が取れなければ戻す仕組み（10） |

HAOS と truenas はアプライアンスなので、中は管理しません。VM の大きさと電源だけを、必要になったら引き継ぎます。

## 記録

| 日付 | ゲスト | 段 | 結果 |
|---|---|---|---|
| 2026-11-23 | 102 | 準備 | vzdump（aduki の local、suspend、21 秒）を取った。APT の一覧が 2025-11-13 から古い（apt-daily が systemd-networkd-wait-online の待ちで失敗している）と分かった |
