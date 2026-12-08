# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。Mamela を実際の家のインフラで動かしている例として公開している。

- ここにある宣言が、家の Control Plane で実際に apply されている（本番の nginx の LXC を含む）。どのゲストを Mamela で管理しているかは、このリポジトリで分かる。ほかの家のインフラ（Terraform、k3s）は別のリポジトリで管理している。
- Token、鍵、Proxmox の接続先は、ここにはない。どれも Control Plane のホストの設定（`providers.toml`、`site.toml`）にある。
- PR やコメントを送っても、反映はされない。mamelacd が受け付けるのは、決めた作者の push と、決めた承認者のコメントだけ。
- PR の commit status とコメントには、mamelacd の plan（どの API を何の値で呼ぶか、guard の結果）がそのまま出る。Mamela が何を確かめてから変えるかの実例として読める。


- `main` に push するだけで反映される（mamelacd が 1 分ごとに pull する。Actions は使わず、無効にしてある）。先頭のコミットの作者が `authors` にいれば、plan して承認し、apply する（`sync = "push"`、Mamela の ADR 0014）。結果は commit status（`mamela/<dir>`）に出る。
- 管理するのは pool `mamela-lab` の中（今は Control Plane だけ）と、guard の設定で名指しした既存のゲスト（今は aduki の LXC 102、nginx）だけ。ほかのゲストは Foreign で、読むだけ。名指しの手順と記録は [docs/migration.md](docs/migration.md)。
- 宣言（Pome のディレクトリ）: `prod/nginx`（本番の 102。引き継いだもので、作り直さない）。検証用の `lab/k3s`、`lab/web` は、mochi を片付けたとき（2026-11-23）に VM を Mamela で削除して外した（git の履歴にある）。Pome の名前が stack になる。
- 宣言から消した物の削除は、push では承認されない。status に出る `mamela approve <digest>` を、Control Plane のホストで実行すると削除される（ADR 0013）。
- 既存の Terraform の管理（`home-infra`）は、ここには移していない。Mamela の境界の外にあるため。



## 編集する場所

`prod/nginx` は独立した宣言（Pome / stack）。宣言を足すときは、ディレクトリを作り、Control Plane の mamelacd の `dirs` に足す。

| 編集したいもの | 場所 |
|---|---|
| 102 の宣言（何を管理するか） | `prod/nginx/src/main.emel` |
| 102 の nginx のサイトの設定 | `prod/nginx/files/default`（書いたあと `nginx -t` で確かめ、通れば reload、通らなければ元に戻る） |
| 102 の更新（セキュリティ更新と point release） | 宣言の変更は要らない。新しい更新が出ると plan が版の一覧を示し、承認を待つ（Control Plane のホストで `mamela approve`、または次の push） |

設定ファイルは、そのままのファイルとして編集する。宣言はそれを相対パスで指し、Mamela が評価のときに読む（生成するスクリプトもコミットする生成物もない）。指したファイルはコミットしないと Control Plane で読めない。

宣言は capability で書く（Mamela Pome 0.5.0、Mamela の ADR 0017・0018）。`main` だけが `Mamela.run` から root の `nodes` と `providers` を受け取る。`providers` は Proxmox の Pome に渡し（`Proxmox.site(providers, site(), |px| ...)`）、Pome が自分の provider を開く。Control Plane は、運用者が信用した Pome の版（`mamela.providers.toml` の `[trusted_pomes]`、`Pome.lock` の hash）でなければ警告し、`strict_pins` なら拒否する。`nodes.Machine(node)` はそのマシンだけを開く。レシピ（`fn nginx(m: use Mamela.Packages + Mamela.Services + Mamela.Files)`）は、型に書いた種類しか、渡されたマシンにしか宣言できない（越えればコンパイルで止まる）。何を自動で、何を承認で変えるかは、今までどおり Control Plane の policy が決める。

## バージョンを更新するとき

ダウンロードするもの（k3s、node_exporter など）を宣言するときは、版を変えたあと `mamela pin <dir>` で sha256 を `mamela.sum` に書き、両方をコミットする（`mamela pin --check <dir>` はネットワークを使わずに確かめる）。

mamelet は Control Plane が配る自前のバイナリで、公開の URL がないので、版と sha256 を宣言に直接書く（マシンの `m.mamelet(version, sha256)`）。配るファイルと宣言の sha256 をそろえる。

