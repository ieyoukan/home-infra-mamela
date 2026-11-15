# home-infra-mamela

家の Proxmox を [Mamela](https://github.com/ieyoukan/mamela) で管理する宣言。非公開（宣言にサイトの値が入る）。

- `main` に push するだけで反映される（mamelacd が 1 分ごとに pull する。Actions は使わない）。先頭のコミットの作者が `authors` にいれば、plan して承認し、apply する（`sync = "push"`、Mamela の ADR 0014）。結果は commit status（`mamela/<dir>`）に出る。
- 管理するのは mochi の pool `mamela-lab` の中だけ。ほかのノードのゲストは Foreign で、読むだけ。
- 宣言（Pome のディレクトリ）: `lab/k3s`、`lab/web`。Pome の名前が stack になる。
- 宣言から消した物の削除は、push では承認されない。status に出る `mamela approve <digest>` を、Control Plane のホストで実行すると削除される（ADR 0013）。
- 既存の Terraform の管理（`home-infra`）は、ここには移していない。Mamela の境界の外にあるため。


