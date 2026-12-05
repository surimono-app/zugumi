# 図組 RC27 の確認方法

自己返信の文字を、曲線と活性区間を保ったまま同じ参加者の右側へ配置します。通常メッセージでは、水平矢印の矢頭を実際の方向で計測し、次の行に残っていた接触を減らします。文字寸法、参加者の並び、送受信者、条件の枝、作者の改行と空行は保持します。安全な空き幅を確保できない文字は元の配置に残し、見本帳で制約を示します。[今回の見本帳](zugumi/evidence/rc27/index.html)には31原稿を収録し、20例は実RC26の図と比較できます。

1. [OPEN.html](OPEN.html) をブラウザーで開きます。サーバーの起動やフォントのインストールは不要です。
2. [31原稿の見本帳](zugumi/evidence/rc27/index.html)で用紙と原稿を選びます。自己返信と活性区間の空き、文字寸法、作者行を前版と比較できます。
3. [A5の実寸PDF](zugumi/evidence/rc27/paper-A5.pdf)と[A4の実寸PDF](zugumi/evidence/rc27/paper-A4.pdf)を、印刷の拡大・縮小なしで確認します。各31ページで、本文超過などの条件は診断ページです。
4. [紙面比較](zugumi/comparison/index.html)では、自分の原稿を貼り付けて用紙・テーマ・組版を比較できます。
5. [変更と受入記録](zugumi/.docs/rc27-acceptance.md)、[照合結果](zugumi/evidence/rc27/verification.json)、[原稿集](zugumi/evidence/rc27/manuscripts.zip)で詳細を確認できます。

ホストへ組み込むJS・型宣言は `zugumi/dist`、使い方は [README](zugumi/README.md) にあります。ソースからのビルドはBun 1.3.14とロックファイルを使用します。依存の初回取得にはレジストリまたはローカルキャッシュが必要です。

固定組版の配置と、作者が指定した改行・空行を保ちます。今回のPDFはLinuxのChromiumで作成し、macOSの実WKWebViewや実紙印刷の確認は含みません。
