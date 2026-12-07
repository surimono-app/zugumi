globalThis.ZugumiCatalog = {
  "manuscripts": [
    {
      "id": "field-notes",
      "name": "自然観察通信の編集工程",
      "source": "flowchart TD\n    subgraph gather [取材と資料集め]\n        invite(観察記録を募る)\n        collect[届いた記録を整理する]\n        subject{観察した場所は？}\n        coast[海辺の記録を選ぶ]\n        woods[林の記録を選ぶ]\n        archive(過去の通信を開く)\n        excerpt[季節の比較記事を探す]\n    end\n    subgraph publish [編集と配布]\n        outline[特集の構成を<br/>決める]\n        layout[誌面を組む]\n        proof[図と本文を校正する]\n        cover[表紙を添える]\n        bind[冊子を綴じる]\n        deliver[観察会で配る]\n        record(配布部数を記録する)\n    end\n\n    invite --> collect\n    collect --> subject\n    subject -->|海辺| coast\n    subject -->|林| woods\n    archive --> excerpt\n    coast --> outline\n    woods --> outline\n    excerpt -.->|比較できる過去記事がある場合| outline\n    outline --> layout\n    layout --> proof\n    proof --> cover\n    cover --> bind\n    bind --> deliver\n    deliver --> record\n"
    },
    {
      "id": "decision",
      "name": "分岐と差し戻し",
      "source": "flowchart TD\n    entry(受付) --> kind{資料はそろった？}\n    kind -->|はい| desk[原稿を校正する]\n    kind -.->|再提出をお願いする| returnDesk[受付へ差し戻す]\n"
    },
    {
      "id": "horizontal",
      "name": "右から左へ",
      "source": "flowchart RL\n    startNode[受付] --> gate{点検}\n    gate -->|完了| doneNode(保存)\n"
    },
    {
      "id": "punctuation",
      "name": "和文の約物と長い条件",
      "source": "flowchart TD\n    entry[岸辺で記録を取る] --> split{「観察日誌」の補記は必要？}\n    split -->|前日までに作成した記録（図版を含む）と照合した場合| result[整理票を作る<br/>午後に再点検]\n"
    },
    {
      "id": "explicit-style",
      "name": "原文の色指定",
      "source": "flowchart TD\n    inlet[受理]:::review --> nextStep[点検]\n    classDef review fill:#f4ede1,stroke:#6c4437,color:#473126\n    style nextStep fill:#edf4ea,stroke:#38513a\n"
    },
    {
      "id": "semicolon",
      "name": "セミコロンの2辺",
      "source": "flowchart TD\nA --> B; B --> C\n"
    },
    {
      "id": "newline",
      "name": "改行で分けた2辺",
      "source": "flowchart TD\nA --> B\nB --> C\n"
    },
    {
      "id": "cycle",
      "name": "循環を含む工程",
      "source": "flowchart TD\n    a[編集] --> b{校正}\n    b -.->|差し戻す| a\n    b -->|確定| c(出稿)\n"
    },
    {
      "id": "proof-loop",
      "name": "再読と差し戻し",
      "source": "flowchart TD\n    subgraph desk[編集部]\n        a[原稿を整える] --> b{校正}\n        b -.->|差し戻す| a\n    end\n    b -->|確認済み| c[最終確認]\n    c -->|再読| c\n    c -->|校了| d(出稿)\n"
    },
    {
      "id": "framed-junction",
      "name": "取材から編集部へ",
      "source": "flowchart LR\n  subgraph F[\"編集部\"]\n    N2{\"原稿に組む\"}\n    subgraph D[\"取材\"]\n      N0([\"海辺を取材\"])\n      N1((\"写真を選ぶ\"))\n    end\n  end\n  subgraph P[\"出版\"]\n    N3[\"校正\"]\n    N4(\"配布\")\n  end\n  N5([\"地図を公開\"])\n  N0 <--> N1\n  N1 ---|条件付き| N2\n  N0 <--> N2\n  N2 o--o N3\n  N3 -.-> N4\n  N1 o--o|臨時| N5\n  style N2 stroke:#9b352c,stroke-width:12px\n  style N5 stroke:#9b352c,stroke-width:5px\n  style N4 stroke:#9b352c,stroke-width:2.5px"
    },
    {
      "id": "bypass-routing",
      "name": "申込から契約まで",
      "source": "flowchart LR\n  N0{\"申込\"}\n  N1[\"要件確認\"]\n  N2(\"見積り\")\n  N3([\"契約\"])\n  N4((\"受付を閉じる\"))\n  N0 -.->|承認| N1\n  N1 -.-> N2\n  N2 ----> N3\n  N0 <--> N3\n  N1 -->|通常| N4\n  N3 ==>|臨時| N4\n  style N1 stroke:#9b352c,stroke-width:8px\n  style N3 stroke:#9b352c,stroke-width:16px"
    },
    {
      "id": "fold-reverse",
      "name": "右から始まる制作工程",
      "source": "flowchart RL\n    plan[春号の企画] --> invite[取材を依頼]\n    invite --> map[地形図を確認]\n    map --> check[道具を点検]\n    check --> gather[現地で採録]\n    gather --> photo[写真を選ぶ]\n    photo --> story[原稿を集める]\n    story --> proof[初校を出す]\n    proof -.->|校了| print[印刷]\n    print --> bind[製本]\n    bind --> ship[発送]\n    ship --> log[台帳を閉じる]\n"
    },
    {
      "id": "fold-horizontal",
      "name": "横に長い春号の制作",
      "source": "flowchart LR\n    plan[春号の企画] --> invite[取材を依頼]\n    invite --> map[地形図を確認]\n    map --> check[道具を点検]\n    check --> gather[現地で採録]\n    gather --> photo[写真を選ぶ]\n    photo --> story[原稿を集める]\n    story --> proof[初校を出す]\n    proof -.->|校了| print[印刷]\n    print --> bind[製本]\n    bind --> ship[発送]\n    ship --> log[台帳を閉じる]\n"
    },
    {
      "id": "fold-branch",
      "name": "海辺と林で分かれる編集工程",
      "source": "flowchart TB\n    start[春号の企画] --> invite[取材を依頼]\n    invite --> gather[現地で採録]\n    gather --> choice{観察した場所は？}\n    choice -->|海辺| coast[海辺の記録を選ぶ]\n    choice -.->|林| woods[林の記録を選ぶ]\n    coast --> join[原稿を集める]\n    woods --> join\n    join --> figures[図版を差す]\n    figures --> proofs[初校を出す]\n    proofs --> numbers[数字を照合]\n    numbers --> title[見出しを確認]\n    title --> close[校了]\n    close --> print[印刷]\n    print --> bind[製本]\n    bind --> send[配布]\n    send --> stock[残部を数える]\n    stock --> archive[報告書を保存]\n    archive --> log[発送記録を開く]\n    log --> copies[部数を照合]\n    copies --> returned[返送を記録]\n    returned --> slip[保管票を作成]\n    slip --> volume[合冊の準備]\n    volume --> index[索引を校正]\n    index --> store[倉庫へ移送]\n    store --> ledger[台帳を閉じる]\n"
    },
    {
      "id": "long-chain",
      "name": "1ページを超える長図",
      "source": "flowchart TD\n    a[春号の企画] --> b[取材を依頼]\n    b --> c[地形図を確認]\n    c --> d[道具を点検]\n    d --> e[現地で採録]\n    e --> f[標本を分類]\n    f --> g[写真を選ぶ]\n    g --> h[原稿を集める]\n    h --> i[初校を出す]\n    i --> j[数字を照合]\n    j --> k[図版を差す]\n    k --> l[見出しを確認]\n    l --> m[校了]\n    m --> n[印刷]\n    n --> o[製本]\n    o --> p[配布]\n    p --> q[残部を数える]\n    q --> r[報告書を保存]\n    r --> s[発送記録を開く]\n    s --> t[部数を照合]\n    t --> u[返送を記録]\n    u --> v[保管票を作成]\n    v --> w[合冊の準備]\n    w --> x[索引を校正]\n    x --> y[倉庫へ移送]\n    y --> z[台帳を閉じる]\n"
    },
    {
      "id": "pocket-decisions",
      "name": "小型判の受付票",
      "source": "flowchart TB\n  start([\"来場受付\"])\n  kinds{\"受付方法は？\"}\n  walk{\"予約済み？\"}\n  mail{\"控えあり？\"}\n  desk{\"申込書の内容を確認できますか？\"}\n  deskok[\"窓口を案内\"]\n  send[\"確認票を印刷\"]\n  help[\"記入を補助\"]\n  done([\"入場券を渡す\"])\n  start --> kinds\n  kinds -->|来場| walk\n  kinds -->|郵送| mail\n  kinds -->|当日| desk\n  walk --> deskok\n  mail --> send\n  desk --> help\n  deskok --> done\n  send --> done\n  help --> done\n"
    },
    {
      "id": "port-relay",
      "name": "港の受渡し記録",
      "source": "flowchart LR\n  open([\"受入\"])\n  arrive[\"入港を確認\"]\n  post[\"船名を記録\"]\n  tag[\"番号を付ける\"]\n  load[\"荷を数える\"]\n  temp[\"品温を測る\"]\n  count[\"数量を照合\"]\n  note[\"伝票を起こす\"]\n  mark[\"受領を記す\"]\n  print[\"控えを印刷\"]\n  move[\"台帳に転記\"]\n  close([\"完了\"])\n  open --> arrive\n  arrive --> post\n  post --> tag\n  tag -.->|船別| load\n  load --> temp\n  temp --> count\n  count --> note\n  note --> mark\n  mark ==>|確認済み| print\n  print --> move\n  move --> close\n"
    },
    {
      "id": "night-press",
      "name": "夜間製版の二重校正",
      "source": "flowchart TB\n  subgraph press[\"夜間製版\"]\n    open([\"受稿\"])\n    read[\"指示を読む\"]\n    first{\"入稿形式は？\"}\n    pdf[\"PDFを検査\"]\n    text[\"本文を展開\"]\n    collect[\"内容を照合\"]\n    draft[\"初校を作る\"]\n    send[\"校正を依頼\"]\n    choice{\"訂正箇所は？\"}\n    page[\"本文を修正\"]\n    photo[\"図版を修正\"]\n    merge[\"再校を出す\"]\n    check[\"見当を確認\"]\n    plate[\"版を作る\"]\n    archive[\"控えを保存\"]\n    exit([\"引渡し\"])\n  end\n  open --> read\n  read --> first\n  first -->|固定| pdf\n  first -.->|編集可| text\n  pdf --> collect\n  text --> collect\n  collect --> draft\n  draft --> send\n  send --> choice\n  choice -->|文字| page\n  choice -->|写真| photo\n  page --> merge\n  photo --> merge\n  merge --> check\n  check --> plate\n  plate --> archive\n  archive --> exit\n"
    },
    {
      "id": "proof-cycles",
      "name": "二段階の差し戻し",
      "source": "flowchart TB\n  get([\"入稿\"])\n  read[\"本文を読む\"]\n  mark[\"訂正を記す\"]\n  merge[\"版を更新\"]\n  proof{\"確認済み？\"}\n  issue[\"再校を出す\"]\n  done([\"校了\"])\n  get --> read\n  read --> mark\n  mark --> merge\n  merge --> proof\n  proof -->|確認済み| done\n  proof -.->|要再校| issue\n  issue -->|再読| read\n  mark -.->|転記を確認| mark\n  issue -.->|修正漏れ| merge\n"
    },
    {
      "id": "archive-nesting",
      "name": "資料の受入と保存",
      "source": "flowchart TB\n  subgraph intake[\"受入窓口\"]\n    get([\"受領\"])\n    note[\"依頼を記す\"]\n  end\n  subgraph archive[\"保存部\"]\n    subgraph studio[\"撮影室\"]\n      shoot[\"全体を撮影\"]\n      back[\"裏面を撮影\"]\n    end\n    subgraph list[\"登録係\"]\n      tag[\"番号を確認\"]\n      attach[\"画像を登録\"]\n    end\n  end\n  done([\"保管完了\"])\n  get --> note\n  note --> shoot\n  note -.->|原票| tag\n  shoot --> back\n  back --> attach\n  tag --> attach\n  attach --> done\n"
    },
    {
      "id": "reverse-batches",
      "name": "右から読む発送票",
      "source": "flowchart RL\n  begin([\"着手\"])\n  order[\"注文を読む\"]\n  slip[\"札を用意\"]\n  pick[\"棚から取る\"]\n  test{\"種別は？\"}\n  glass[\"割れを確認\"]\n  tin[\"封を確認\"]\n  merge[\"品数を照合\"]\n  paper[\"控えを作る\"]\n  box[\"箱を閉じる\"]\n  tie[\"帯を掛ける\"]\n  code[\"番号を読む\"]\n  load[\"便へ渡す\"]\n  ender([\"完了\"])\n  begin --> order\n  order --> slip\n  slip --> pick\n  pick --> test\n  test -->|瓶| glass\n  test -->|缶| tin\n  glass --> merge\n  tin --> merge\n  merge --> paper\n  paper --> box\n  box --> tie\n  tie --> code\n  code --> load\n  load --> ender\n"
    },
    {
      "id": "cross-index",
      "name": "索引の相互参照",
      "source": "flowchart TB\n  get([\"原稿\"])\n  choose{\"索引の種別\"}\n  people[\"人名を抽出\"]\n  topics[\"用語を抽出\"]\n  key[\"読みを付ける\"]\n  sort[\"語を並べる\"]\n  cite[\"参照を照合\"]\n  done([\"索引確定\"])\n  get --> choose\n  choose --> people\n  choose --> topics\n  people --> key\n  topics --> sort\n  people -.->|別名| sort\n  key --> cite\n  sort --> cite\n  cite --> done\n"
    },
    {
      "id": "parallel-desk",
      "name": "貸出票と返却票",
      "source": "flowchart BT\n  subgraph loans[\"貸出\"]\n    req([\"申請\"])\n    card[\"登録票<br/>受付番号\"]\n    loan[\"貸出を記す\"]\n    receipt([\"控えを渡す\"])\n  end\n  subgraph returns[\"返却\"]\n    give([\"返却受付\"])\n    test{\"破損は？\"}\n    repair[\"修理を記録\"]\n    shelf([\"棚へ戻す\"])\n  end\n  req --> card\n  card --> loan\n  loan --> receipt\n  give --> test\n  test -.->|あり| repair\n  test -->|なし| shelf\n  repair --> shelf\n"
    },
    {
      "id": "proof-tb",
      "name": "校正刷りを回す（上から下）",
      "source": "flowchart TB\n  A[\"A　受付\"]\n  B[\"B　依頼\"]\n  C[\"C　採録\"]\n  D[\"D　整理\"]\n  E[\"E　校正\"]\n  F[\"F　校了\"]\n  G[\"G　製版\"]\n  H[\"H　印刷\"]\n  I[\"I　配布\"]\n  A --> B\n  B --> C\n  C --> D\n  D --> E\n  E --> F\n  F --> G\n  G --> H\n  H --> I\n"
    },
    {
      "id": "proof-lr",
      "name": "校正刷りを回す（左から右）",
      "source": "flowchart LR\n  A[\"A　受付\"]\n  B[\"B　依頼\"]\n  C[\"C　採録\"]\n  D[\"D　整理\"]\n  E[\"E　校正\"]\n  F[\"F　校了\"]\n  G[\"G　製版\"]\n  H[\"H　印刷\"]\n  I[\"I　配布\"]\n  A --> B\n  B --> C\n  C --> D\n  D --> E\n  E --> F\n  F --> G\n  G --> H\n  H --> I\n"
    },
    {
      "id": "proof-rl",
      "name": "校正刷りを回す（右から左）",
      "source": "flowchart RL\n  A[\"A　受付\"]\n  B[\"B　依頼\"]\n  C[\"C　採録\"]\n  D[\"D　整理\"]\n  E[\"E　校正\"]\n  F[\"F　校了\"]\n  G[\"G　製版\"]\n  H[\"H　印刷\"]\n  I[\"I　配布\"]\n  A --> B\n  B --> C\n  C --> D\n  D --> E\n  E --> F\n  F --> G\n  G --> H\n  H --> I\n"
    },
    {
      "id": "proof-bt",
      "name": "校正刷りを回す（下から上）",
      "source": "flowchart BT\n  A[\"A　受付\"]\n  B[\"B　依頼\"]\n  C[\"C　採録\"]\n  D[\"D　整理\"]\n  E[\"E　校正\"]\n  F[\"F　校了\"]\n  G[\"G　製版\"]\n  H[\"H　印刷\"]\n  I[\"I　配布\"]\n  A --> B\n  B --> C\n  C --> D\n  D --> E\n  E --> F\n  F --> G\n  G --> H\n  H --> I\n"
    },
    {
      "id": "six-steps",
      "name": "六工程の横組",
      "source": "flowchart LR\n  N1[\"工程1\"]\n  N2[\"工程2\"]\n  N3[\"工程3\"]\n  N4[\"工程4\"]\n  N5[\"工程5\"]\n  N6[\"工程6\"]\n  N1 --> N2\n  N2 --> N3\n  N3 --> N4\n  N4 --> N5\n  N5 --> N6\n"
    },
    {
      "id": "revision-loop",
      "name": "差し戻しのある長い編集工程",
      "source": "flowchart TB\n  scope[\"題材を選ぶ\"] --> survey[\"既刊を調べる\"]\n  survey --> aim[\"読者を決める\"]\n  aim --> draft[\"目次を作る\"]\n  draft --> estimate[\"費用を試算\"]\n  estimate --> submit\n  submit[\"企画を提出\"] --> review[\"担当を決める\"]\n  review --> brief[\"資料を確認\"]\n  brief --> invite[\"取材を依頼\"]\n  invite --> gather[\"原稿を受領\"]\n  gather --> edit[\"本文を編集\"]\n  edit --> proof{\"校正の結果は？\"}\n  proof -.->|要修正| revise[\"指摘を反映\"]\n  revise --> edit\n  proof -->|校了| close[\"版を確定\"]\n  close --> plate[\"版を出力\"]\n  plate --> print[\"本文を印刷\"]\n  print --> bind[\"製本\"]\n  bind --> send[\"発送\"]\n  send --> log[\"部数を記録\"]\n  log --> store[\"保存\"]\n"
    },
    {
      "id": "two-kanji",
      "name": "二字の判定と七つの分岐",
      "source": "flowchart TB\n  start([\"資料を開く\"])\n  done([\"確認完了\"])\n  q0{\"例示\"}\n  q1{\"分類\"}\n  q2{\"保存\"}\n  q3{\"撮影\"}\n  q4{\"照合\"}\n  q5{\"転記\"}\n  q6{\"受領\"}\n  start --> q0\n  q0 --> done\n  start --> q1\n  q1 --> done\n  start --> q2\n  q2 --> done\n  start --> q3\n  q3 --> done\n  start --> q4\n  q4 --> done\n  start --> q5\n  q5 --> done\n  start --> q6\n  q6 --> done\n"
    },
    {
      "id": "independent-desks",
      "name": "音声と写真の独立した受付",
      "source": "flowchart BT\n  subgraph A[\"音声\"]\n    direction LR\n    N0{\"録音\"}\n    N1[\"整音\"]\n    N2(\"納品\")\n  end\n  subgraph B[\"写真\"]\n    direction LR\n    N3([\"写真選定\"])\n    N4((\"色調整\"))\n    N5{\"配信\"}\n  end\n  N0 --> N1\n  N1 x--x|条件付き| N2\n  N3 o--o N4\n  N4 o--o|記録| N5\n  style N3 stroke:#9b352c,stroke-width:12px\n  style N4 stroke:#9b352c,stroke-width:16px"
    },
    {
      "id": "by-paper-budget",
      "name": "本文寸法で読み順を切り替える",
      "source": "flowchart LR\n  %% zugumi: fold=auto style=return fit=auto\n  %% zugumi: [width<=125mm] lanes=3\n  A[変更を提案] --> B[要件を確認] --> C[影響を調査]\n  C --> D[設計を比較] --> E[変更を実装] --> F[検証を実行]\n  F --> G[差分を確認] --> H[配布を承認] --> I[運用を確認]\n"
    },
    {
      "id": "nested-delivery",
      "name": "入れ子の部署で配布を進める",
      "source": "flowchart RL\n  %% zugumi: fold=branches lanes=4 style=return\n  subgraph release[\"リリースパイプライン\"]\n    subgraph build[\"ビルドと検証\"]\n      revision[\"対象コミットを固定\"]\n      lockfile[\"依存を復元\"]\n      lint[\"静的解析\"]\n      unit[\"単体テスト\"]\n      contract[\"契約テスト\"]\n      compile[\"イメージをビルド\"]\n      sign[\"署名を付与\"]\n      registry[\"レジストリへ保存\"]\n    end\n    subgraph deploy[\"本番への配信\"]\n      resolve[\"ダイジェストを照合\"]\n      plan[\"配信計画を承認\"]\n      canary[\"一部へ配信\"]\n      observe[\"エラー率を確認\"]\n      expand[\"全体へ配信\"]\n      tag[\"公開タグを付与\"]\n      audit[\"監査記録を保存\"]\n      report[\"変更履歴を更新\"]\n    end\n  end\n  revision --> lockfile --> lint --> unit --> contract --> compile --> sign --> registry\n  registry --> resolve --> plan --> canary --> observe --> expand --> tag --> audit --> report\n  revision -.->|コミットID| audit\n"
    },
    {
      "id": "webhook-release",
      "name": "受付からWebhook通知まで",
      "source": "flowchart LR\n  %% zugumi: fold=branches lanes=7 style=return\n  opened[\"PRを作成\"]\n  reported[\"PRへ結果を通知\"]\n  subgraph release[\"変更の検証と公開\"]\n    subgraph checks[\"自動検証\"]\n      pin[\"リビジョンを固定\"]\n      cache[\"依存を復元\"]\n      test[\"回帰試験\"]\n      build[\"成果物を作成\"]\n      attest[\"署名を検査\"]\n      archive[\"成果物を保存\"]\n    end\n    approval[\"公開を承認\"]\n    subgraph rollout[\"段階配信\"]\n      target[\"対象を指定\"]\n      backup[\"旧版を保持\"]\n      canary[\"テスト配信\"]\n      monitor[\"エラーを集計\"]\n      deploy[\"全面配信\"]\n      record[\"配信結果を記録\"]\n    end\n  end\n  opened --> pin --> cache --> test --> build --> attest --> archive --> approval\n  approval --> target --> backup --> canary --> monitor --> deploy --> record --> reported\n  archive -.->|成果物ID| record\n"
    },
    {
      "id": "vertical-handoff",
      "name": "担当をまたぐ縦の引き継ぎ",
      "source": "flowchart TB\n  %% zugumi: fold=branches lanes=4 style=return\n  subgraph request[\"注文の処理\"]\n    direction TB\n    subgraph sync[\"同期処理・API\"]\n      direction LR\n      auth[\"認証\"]\n      input[\"入力を検証\"]\n      key[\"重複を確認\"]\n      save[\"注文を保存\"]\n      outbox[\"イベントを記録\"]\n      commit[\"コミット\"]\n    end\n    subgraph asyncworker[\"非同期処理・ワーカー\"]\n      direction RL\n      poll[\"未送信を取得\"]\n      lease[\"処理権を確保\"]\n      send[\"イベントを送信\"]\n      receipt[\"受領を確認\"]\n      done[\"送信済みを記録\"]\n      metric[\"メトリクスを更新\"]\n    end\n  end\n  auth --> input --> key --> save --> outbox --> commit\n  commit --> poll --> lease --> send --> receipt --> done --> metric\n  key -.->|相関ID| done\n"
    },
    {
      "id": "nested-exit-TB-03",
      "name": "編集部の二つの折れ角",
      "source": "flowchart TB\n  subgraph F[\"編集部\"]\n    N2[\"原稿に組む\"]\n    subgraph D[\"取材\"]\n      N0[\"海辺を取材\"]\n      N1[\"写真を選ぶ\"]\n    end\n  end\n  subgraph P[\"出版\"]\n    N3[\"校正\"]\n    N4[\"配布\"]\n  end\n  N5[\"地図を公開\"]\n  N0 --> N1\n  N1 ==> N2\n  N0 ---|再確認| N2\n  N2 <--> N3\n  N3 x--x N4\n  N1 o--o N5"
    },
    {
      "id": "nested-exit-LR-05",
      "name": "編集部から出版へ・左始まり",
      "source": "flowchart LR\n  subgraph F[\"編集部\"]\n    N2((\"原稿に組む\"))\n    subgraph D[\"取材\"]\n      N0(\"海辺を取材\")\n      N1([\"写真を選ぶ\"])\n    end\n  end\n  subgraph P[\"出版\"]\n    N3{\"校正\"}\n    N4[\"配布\"]\n  end\n  N5(\"地図を公開\")\n  N0 ----> N1\n  N1 ==> N2\n  N0 o--o|再確認| N2\n  N2 o--o N3\n  N3 <--> N4\n  N1 --- N5\n  style N5 stroke:#9b352c,stroke-width:2.5px\n  style N1 stroke:#9b352c,stroke-width:5px\n  style N2 stroke:#9b352c,stroke-width:8px"
    },
    {
      "id": "nested-exit-RL-11",
      "name": "編集部から出版へ・右始まり",
      "source": "flowchart RL\n  subgraph F[\"編集部\"]\n    N2{\"原稿に組む\"}\n    subgraph D[\"取材\"]\n      N0([\"海辺を取材\"])\n      N1((\"写真を選ぶ\"))\n    end\n  end\n  subgraph P[\"出版\"]\n    N3[\"校正\"]\n    N4(\"配布\")\n  end\n  N5([\"地図を公開\"])\n  N0 ----> N1\n  N1 -.->|条件付き| N2\n  N0 --- N2\n  N2 -.->|記録| N3\n  N3 x--x|通常| N4\n  N1 x--x N5\n  style N4 stroke:#9b352c,stroke-width:2.5px\n  style N2 stroke:#9b352c,stroke-width:12px\n  style N1 stroke:#9b352c,stroke-width:8px"
    },
    {
      "id": "fold-nested-RL",
      "name": "入れ子の枠・右から左",
      "source": "flowchart RL\nsubgraph frame[\"編集部\"]\nsubgraph inner[\"校正\"]\n  N0[\"01 取材\"]\n  N1[\"02 原稿\"]\n  N2[\"03 編集\"]\n  N3[\"04 校正\"]\n  N4{\"05 印刷\"}\n  N5[\"06 配布\"]\n  N6[\"07 取材\"]\n  N7[\"08 原稿\"]\n  N8[\"09 編集\"]\n  N9[\"10 校正\"]\n  N10[\"11 印刷\"]\n  N11[\"12 配布\"]\n  N12[\"13 取材\"]\n  N13[\"14 原稿\"]\n  N14[\"15 編集\"]\n  N15[\"16 校正\"]\n  N16[\"17 印刷\"]\nend\nend\n  N0 --> N1\n  N1 --> N2\n  N2 --> N3\n  N3 --> N4\n  N4 -->|海辺| N5\n  N4 -.->|林| N6\n  N5 --> N7\n  N6 --> N7\n  N7 --> N8\n  N8 --> N9\n  N9 --> N10\n  N10 --> N11\n  N11 --> N12\n  N12 --> N13\n  N13 --> N14\n  N14 --> N15\n  N15 --> N16"
    },
    {
      "id": "long-framed-sections-RL-28",
      "name": "グループ間の長い接続・右から左・28工程",
      "source": "flowchart RL\n  subgraph G0[\"受付\"]\n    n0(\"01 申込内容を確認\")\n    n1[\"02 資料を整理\"]\n    n2[\"03 見積りを作成\"]\n    n3{\"04 原稿を点検\"}\n    n4[\"05 写真を選ぶ\"]\n    n5[\"06 条件を照合\"]\n    n6(\"07 編集部に送付\")\n    n7[\"08 校了を記録\"]\n    n8[\"09 配布部数を確認\"]\n    n9[\"10 台帳に登録\"]\n    n10[\"11 申込内容を確認\"]\n    n11[\"12 資料を整理\"]\n    n12(\"13 見積りを作成\")\n    n13[\"14 原稿を点検\"]\n  end\n  subgraph G1[\"編集部\"]\n    n14[\"15 写真を選ぶ\"]\n    n15[\"16 条件を照合\"]\n    n16[\"17 編集部に送付\"]\n    n17[\"18 校了を記録\"]\n    n18(\"19 配布部数を確認\")\n    n19[\"20 台帳に登録\"]\n    n20[\"21 申込内容を確認\"]\n    n21[\"22 資料を整理\"]\n    n22{\"23 見積りを作成\"}\n    n23[\"24 原稿を点検\"]\n    n24(\"25 写真を選ぶ\")\n    n25[\"26 条件を照合\"]\n    n26[\"27 編集部に送付\"]\n    n27[\"28 校了を記録\"]\n  end\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 -->|通常| n4\n  n3 -.->|再確認| n5\n  n4 --> n6\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n  n11 --> n12\n  n12 --> n13\n  n13 --> n14\n  n14 --> n15\n  n15 --> n16\n  n16 --> n17\n  n17 --> n18\n  n18 --> n19\n  n19 --> n20\n  n20 --> n21\n  n21 --> n22\n  n22 -->|通常| n23\n  n22 -.->|再確認| n24\n  n23 --> n25\n  n24 --> n25\n  n25 --> n26\n  n26 --> n27\n  n1 -.->|別便で送付| n26\n  style n1 stroke:#753b2c,stroke-width:6px\n  style n25 stroke:#753b2c,stroke-width:6px"
    },
    {
      "id": "long-parallel-review-LR-20",
      "name": "並行する確認線・左から右・20工程",
      "source": "flowchart LR\n  n0(\"01 申込内容を確認\")\n  n1[\"02 資料を整理\"]\n  n2[\"03 見積りを作成\"]\n  n3[\"04 原稿を点検\"]\n  n4[\"05 写真を選ぶ\"]\n  n5[\"06 条件を照合\"]\n  n6(\"07 編集部に送付\")\n  n7[\"08 校了を記録\"]\n  n8[\"09 配布部数を確認\"]\n  n9[\"10 台帳に登録\"]\n  n10[\"11 申込内容を確認\"]\n  n11[\"12 資料を整理\"]\n  n12(\"13 見積りを作成\")\n  n13[\"14 原稿を点検\"]\n  n14[\"15 写真を選ぶ\"]\n  n15[\"16 条件を照合\"]\n  n16[\"17 編集部に送付\"]\n  n17[\"18 校了を記録\"]\n  n18(\"19 配布部数を確認\")\n  n19[\"20 台帳に登録\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n  n11 --> n12\n  n12 --> n13\n  n13 --> n14\n  n14 --> n15\n  n15 --> n16\n  n16 --> n17\n  n17 --> n18\n  n18 --> n19\n  n1 o--o|照合| n2\n  n1 x--x|確認| n3\n  n6 o--o|照合| n7\n  n6 x--x|確認| n8\n  n11 o--o|照合| n12\n  n11 x--x|確認| n13\n  n16 o--o|照合| n17\n  n16 x--x|確認| n18"
    },
    {
      "id": "long-review-loops-TB-20",
      "name": "差し戻しと保留・上から下・20工程",
      "source": "flowchart TB\n  n0(\"01 申込内容を確認\")\n  n1[\"02 資料を整理\"]\n  n2[\"03 見積りを作成\"]\n  n3[\"04 原稿を点検\"]\n  n4[\"05 写真を選ぶ\"]\n  n5[\"06 条件を照合\"]\n  n6(\"07 編集部に送付\")\n  n7[\"08 校了を記録\"]\n  n8[\"09 配布部数を確認\"]\n  n9[\"10 台帳に登録\"]\n  n10[\"11 申込内容を確認\"]\n  n11[\"12 資料を整理\"]\n  n12(\"13 見積りを作成\")\n  n13[\"14 原稿を点検\"]\n  n14[\"15 写真を選ぶ\"]\n  n15[\"16 条件を照合\"]\n  n16[\"17 編集部に送付\"]\n  n17[\"18 校了を記録\"]\n  n18(\"19 配布部数を確認\")\n  n19[\"20 台帳に登録\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n  n11 --> n12\n  n12 --> n13\n  n13 --> n14\n  n14 --> n15\n  n15 --> n16\n  n16 --> n17\n  n17 --> n18\n  n18 --> n19\n  n3 -.->|差し戻す| n1\n  n3 -->|保留| n3\n  n9 -.->|差し戻す| n7\n  n9 -->|保留| n9\n  n15 -.->|差し戻す| n13\n  n15 -->|保留| n15"
    },
    {
      "id": "dev-request-path",
      "name": "購入リクエストの境界",
      "diagramType": "flowchart",
      "purpose": "購入画面から注文確定までの同期呼び出しと、確定後の非同期通知を示す。",
      "source": "flowchart TB\nclient[購入画面] --> edge[受付]\nedge --> order[注文API]\norder --> save[注文と通知予定を保存]\nsave --> done[受付完了]\nsave -. 通知予定を取得 .-> worker[配送ワーカー]\nworker --> notify[発送通知]\n"
    },
    {
      "id": "dev-ports-adapters",
      "name": "注文システムの依存方向",
      "diagramType": "flowchart",
      "purpose": "入力と出力の境界を分け、注文サービスが利用する契約と、契約を実装する部品を記録する。",
      "source": "flowchart TB\nhttp[HTTP受付] --> svc[注文サービス]\ncli[バッチ受付] --> svc\nsvc --> ledger[注文保存契約]\nsvc --> pay[決済契約]\nsql[SQL実装] -. 実装 .-> ledger\nadapter[決済アダプター] -. 実装 .-> pay\n"
    },
    {
      "id": "dev-outbox-boundary",
      "name": "通知を失わない保存境界",
      "diagramType": "flowchart",
      "purpose": "更新と送信予定を同じトランザクションで保存し、コミット後に配信する。",
      "source": "flowchart TB\nsubgraph tx[同一トランザクション]\n  change[注文を更新] --> enqueue[通知予定を記録] --> commit[確定]\nend\nsubgraph sender[配信ワーカー]\n  fetch[未配信を取得] --> send[外部へ送信] --> mark[配信済みに更新]\nend\ncommit -. 次の巡回 .-> fetch\n"
    },
    {
      "id": "dev-read-model",
      "name": "検索用の読み取りモデル",
      "diagramType": "flowchart",
      "purpose": "正本の更新から検索索引を作成し、照会時には索引を利用する。",
      "source": "flowchart TB\napi[更新API] --> main[正本]\nmain --> stream[更新イベント]\nstream --> indexer[索引ワーカー]\nindexer --> idx[検索索引]\nquery[検索API] --> idx\nidx --> result[検索結果]\n"
    },
    {
      "id": "dev-site-topology",
      "name": "Web・DB・保管領域の物理配置",
      "diagramType": "architecture-beta",
      "purpose": "APIが受けた書類をDBへ登録し、原本はオブジェクト保管領域へ保存する構成を示す。",
      "source": "architecture-beta\n  group edge(cloud)[Public]\n  group core(server)[Private]\n  service gateway(internet)[Gateway] in edge\n  service api(server)[API] in core\n  service db(database)[Primary] in core\n  service objects(disk)[Files] in core\n  gateway:R -- L:api\n  api:R -- L:db\n  api:B -- T:objects\n"
    },
    {
      "id": "dev-booking-context",
      "name": "予約サービスのシステム境界",
      "diagramType": "C4Context",
      "purpose": "予約担当者、予約システム、外部通知サービスの責任範囲をコンテキスト図に置く。",
      "source": "C4Context\n  Person(staff, \"受付担当\", \"来店日時を登録する\")\n  System(book, \"予約台帳\", \"来店枠と受付履歴を管理\")\n  System_Ext(notice, \"通知サービス\", \"確認メールを配信\")\n  Rel(staff, book, \"予約を登録\")\n  Rel(book, notice, \"予約を通知\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-payment-idempotency",
      "name": "二重送信と注文の再利用",
      "diagramType": "sequenceDiagram",
      "purpose": "同じ内容の購入リクエストを同じ受付キーで再送する例。注文とキーを一緒に確定し、同時に届いた再送には先行処理の確定後に同じ注文番号を返す。",
      "source": "sequenceDiagram\n  autonumber\n  actor U as 購入画面\n  participant A as 注文受付\n  participant D as 保存先\n  U->>A: 注文と受付キー\n  A->>D: 注文とキーを一括保存\n  alt 新規のキー\n    D-->>A: 新規の注文番号\n  else 処理済み\n    A->>D: 前の結果を照会\n    D-->>A: 保存済みの注文番号\n  end\n  A-->>U: 注文番号\n"
    },
    {
      "id": "dev-cache-validator",
      "name": "条件付き取得と再検証",
      "diagramType": "sequenceDiagram",
      "purpose": "APIが返したETagを次の一覧取得で送る。保存済みの版が有効なら304、更新があれば新しい本文とETagを返す。",
      "source": "sequenceDiagram\n  participant C as 一覧画面\n  participant A as API\n  C->>A: 初回の取得\n  A-->>C: 本文とETag\n  C->>A: If-None-Match\n  alt 版が同じ\n    A-->>C: 304\n  else 更新あり\n    A-->>C: 200と新しいETag\n  end\n"
    },
    {
      "id": "dev-webhook-replay",
      "name": "通知再送と受信側の重複排除",
      "diagramType": "sequenceDiagram",
      "purpose": "通知送信が再試行されても、受信側の処理結果が一度だけ反映される条件を示す。",
      "source": "sequenceDiagram\n  participant S as 配信元\n  participant R as 受信API\n  participant D as 受信履歴\n  S->>R: 通知とイベントID\n  R->>D: IDを記録し更新\n  Note over S,R: 成功応答が届かない\n  S->>R: 同じIDで再送\n  R->>D: 処理済みか照会\n  D-->>R: 処理済み\n  R-->>S: 受理\n"
    },
    {
      "id": "dev-parallel-quote",
      "name": "見積の並列計算",
      "diagramType": "sequenceDiagram",
      "purpose": "見積APIが運賃計算と在庫照会を並行して呼び、両方の結果を集めて応答する。",
      "source": "sequenceDiagram\n  participant A as 見積API\n  participant S as 運賃計算\n  participant I as 在庫照会\n  par 配送費\n    A->>S: 地域と重量\n    S-->>A: 配送料\n  and 在庫数\n    A->>I: 商品と数量\n    I-->>A: 引当可能数\n  end\n  Note over A: 見積結果を確定\n"
    },
    {
      "id": "dev-aggregate-order",
      "name": "注文集約と金額の値",
      "diagramType": "classDiagram",
      "purpose": "注文、明細、金額の関係と、合計を計算する責任を示す。",
      "source": "classDiagram\n  direction TB\n  class Order {\n    +String number\n    +total() Money\n    +confirm()\n  }\n  class OrderLine {\n    +int quantity\n    +subtotal() Money\n  }\n  class Money {\n    +int amount\n    +String currency\n  }\n  Order \"1\" *-- \"1..*\" OrderLine : lines\n  OrderLine --> Money : unitPrice\n"
    },
    {
      "id": "dev-storage-contract",
      "name": "保管契約の実装を差し替える",
      "diagramType": "classDiagram",
      "purpose": "保存契約をアプリケーション層に置き、ローカルとクラウドの二実装を接続する。",
      "source": "classDiagram\n  direction TB\n  class BlobStore {\n    <<interface>>\n    +put(bytes) Key\n    +get(key) Bytes\n  }\n  class ImportService {\n    +run(file)\n  }\n  ImportService ..> BlobStore : uses\n  LocalStore ..|> BlobStore\n  ObjectStore ..|> BlobStore\n"
    },
    {
      "id": "dev-order-lifecycle",
      "name": "注文の出荷と取消",
      "diagramType": "stateDiagram-v2",
      "purpose": "未確定から受付済みを経て出荷または取消へ進む、注文状態の制約を示す。",
      "source": "stateDiagram-v2\n  state \"未確定\" as Draft\n  state \"受付済\" as Accepted\n  state \"出荷済\" as Shipped\n  state \"取消済\" as Cancelled\n  [*] --> Draft\n  Draft --> Accepted: 注文を確定\n  Draft --> Cancelled: 破棄\n  Accepted --> Shipped: 出荷\n  Accepted --> Cancelled: 出荷前の取消\n  Shipped --> [*]\n  Cancelled --> [*]\n"
    },
    {
      "id": "dev-job-retry",
      "name": "ジョブの再試行と打ち切り",
      "diagramType": "stateDiagram-v2",
      "purpose": "ジョブを取得し、失敗回数が上限に達した場合だけ隔離へ進める。",
      "source": "stateDiagram-v2\n  state \"待機\" as Queued\n  state \"処理中\" as Running\n  state \"再試行待ち\" as Backoff\n  state \"完了\" as Done\n  state \"隔離\" as Dead\n  [*] --> Queued\n  Queued --> Running: 取得\n  Running --> Backoff: 再試行可能\n  Backoff --> Queued: 時間経過\n  Running --> Dead: 上限到達\n  Running --> Done: 成功\n  Done --> [*]\n  Dead --> [*]\n"
    },
    {
      "id": "dev-approval-revision",
      "name": "承認と差し戻し",
      "diagramType": "stateDiagram-v2",
      "purpose": "編集、審査、承認の順序と、修正依頼が出た場合の循環を示す。",
      "source": "stateDiagram-v2\n  state \"編集中\" as Edit\n  state \"審査中\" as Review\n  state \"修正中\" as Revising\n  state \"承認済\" as Approved\n  [*] --> Edit\n  Edit --> Review: 提出\n  Review --> Revising: 修正依頼\n  Revising --> Review: 再提出\n  Review --> Approved: 承認\n  Approved --> [*]\n"
    },
    {
      "id": "dev-tenant-membership",
      "name": "テナント・利用者・所属",
      "diagramType": "erDiagram",
      "purpose": "組織と利用者の多対多を所属テーブルに分解し、所属ごとに権限を持たせる。",
      "source": "erDiagram\n  TENANT ||--o{ MEMBERSHIP : contains\n  PERSON ||--o{ MEMBERSHIP : joins\n  TENANT {\n    int id PK\n    string name\n  }\n  PERSON {\n    int id PK\n    string email\n  }\n  MEMBERSHIP {\n    int tenant_id PK,FK\n    int person_id PK,FK\n    string role\n  }\n"
    },
    {
      "id": "dev-stock-ledger",
      "name": "在庫残数と入出庫履歴",
      "diagramType": "erDiagram",
      "purpose": "保管場所ごとの在庫口座と、そこへ計上された増減の証跡をモデル化する。",
      "source": "erDiagram\n  ITEM ||--o{ STOCK_ACCOUNT : tracks\n  DEPOT ||--o{ STOCK_ACCOUNT : holds\n  STOCK_ACCOUNT ||--o{ MOVEMENT : records\n  ITEM {\n    int id PK\n  }\n  DEPOT {\n    int id PK\n  }\n  STOCK_ACCOUNT {\n    int id PK\n    int item_id FK\n    int depot_id FK\n  }\n  MOVEMENT {\n    int id PK\n    int account_id FK\n    int quantity\n    string reason\n  }\n"
    },
    {
      "id": "dev-document-revisions",
      "name": "文書の版と添付の関連",
      "diagramType": "erDiagram",
      "purpose": "同じ文書に複数の版を持たせ、添付を版単位で固定する。",
      "source": "erDiagram\n  DOCUMENT ||--|{ REVISION : versions\n  REVISION ||--o{ ATTACHMENT : attaches\n  DOCUMENT {\n    int id PK\n    string title\n  }\n  REVISION {\n    int id PK\n    int document_id FK\n    int number\n  }\n  ATTACHMENT {\n    int id PK\n    int revision_id FK\n    string object_key\n  }\n"
    },
    {
      "id": "dev-schema-expand",
      "name": "列追加を段階的に展開",
      "diagramType": "flowchart",
      "purpose": "新旧の列を並行して更新する。補完後に件数と値を照合して読み取りを切り替え、旧版が停止してから旧列を削除する。",
      "source": "flowchart TB\n  %% zugumi: fold=auto when=elongated style=auto fit=auto minFontPt=8\n  add[新列を追加] --> dual[新旧列へ書く]\n  dual --> backfill[既存行を補完]\n  backfill --> check{件数と値が一致}\n  check -->|不一致| repair[差分を補修]\n  repair --> backfill\n  check -->|一致| read[新列から読む]\n  read --> drain[旧版の終了を確認] --> stop[旧列への書込終了] --> drop[旧列を削除]\n"
    },
    {
      "id": "dev-rebuild-index",
      "name": "検索索引を無停止で交換",
      "diagramType": "flowchart",
      "purpose": "新索引を別名で作り、差分追従後に参照先を切り替える。",
      "source": "flowchart TB\n  create[新索引を作成] --> start[開始位置を保存]\n  start --> load[全件を投入] --> replay[差分を再生]\n  replay --> compare{照合結果}\n  compare -->|一致| swap[参照名を切替]\n  compare -->|差あり| keep[旧索引を継続]\n"
    },
    {
      "id": "dev-pr-before",
      "name": "PRの変更前・同期発送",
      "diagramType": "flowchart",
      "purpose": "改修前の購入APIでは、受付から配送会社の応答までを一回のリクエスト内で待つ。",
      "source": "flowchart LR\n  %% zugumi: lanes=2 style=snake\n  req[購入を受付] --> save[注文を登録]\n  save --> send[配送先へ送信] --> wait[配送先の応答待ち]\n  wait --> reply[購入完了を返す]\n"
    },
    {
      "id": "dev-pr-after",
      "name": "PRの変更後・発送を分離",
      "diagramType": "flowchart",
      "purpose": "変更後は通知予定を保存して応答し、別ワーカーで発送を進める。",
      "source": "flowchart TB\n  req[購入を受付] --> tx[注文と通知予定を保存]\n  tx --> reply[購入完了を返す]\n  tx -. 受け渡し .-> poll[通知予定を取得]\n  poll --> send[発送を依頼] --> mark[完了を記録]\n"
    },
    {
      "id": "dev-pr-alias-contract",
      "name": "API互換期間の契約",
      "diagramType": "flowchart",
      "purpose": "旧名と新名で届く入力を同じ内部モデルへ変換し、段階的な移行中に返す形式を決める。",
      "source": "flowchart TB\n  req[入力受付] --> check{指定された名前}\n  check -->|旧名| old[旧名から変換]\n  check -->|新名| fresh[新名を使用]\n  check -->|両方| err[検証エラー]\n  check -->|無指定| err\n  old --> model[共通モデル]\n  fresh --> model\n  model --> reply[公開形式で応答]\n"
    },
    {
      "id": "dev-pr-test-scope",
      "name": "変更範囲からテストを選ぶ",
      "diagramType": "flowchart",
      "purpose": "画面だけ、APIだけ、両方の変更に対応して、必要なテストを選ぶ。",
      "source": "flowchart TB\n  diff[変更ファイルを確認] --> layers{変更範囲}\n  layers -->|画面| ui[画面テスト]\n  layers -->|API| api[APIテスト]\n  layers -->|両方| contract[契約テスト]\n  contract --> ui\n  contract --> api\n  ui --> result[結果を集約]\n  api --> result\n"
    },
    {
      "id": "dev-hotfix-branches",
      "name": "修正版を開発ブランチへ戻す",
      "diagramType": "gitGraph",
      "purpose": "本番向け緊急修正を先に公開し、並行開発する変更にも同じ修正を取り込む。",
      "source": "gitGraph\n  commit id: \"base\"\n  branch feature\n  checkout feature\n  commit id: \"work\"\n  checkout main\n  branch hotfix\n  checkout hotfix\n  commit id: \"patch\"\n  checkout main\n  merge hotfix tag: \"v1.1\"\n  checkout feature\n  merge main\n  commit id: \"resume\"\n"
    },
    {
      "id": "dev-optimistic-edit",
      "name": "同じ文書を同時編集",
      "diagramType": "sequenceDiagram",
      "purpose": "二つの画面が同じ版を読み、先の保存後に古い版の保存を拒否する。",
      "source": "sequenceDiagram\n  participant A as 画面A\n  participant S as 保存API\n  participant B as 画面B\n  Note over A,B: 両画面は版7を表示\n  A->>S: 版7を更新\n  S-->>A: 版8で保存\n  B->>S: 版7を更新\n  S-->>B: 競合応答\n  B->>S: 最新版を取得\n  S-->>B: 版8を返す\n"
    },
    {
      "id": "dev-canary-release",
      "name": "段階配信と中止判定",
      "diagramType": "flowchart",
      "purpose": "限定した利用者に配信し、観測値を基に拡大するか旧版へ戻すか決める。",
      "source": "flowchart TB\n  build[版を固定] --> pilot[一部へ配信]\n  pilot --> watch[失敗率を観測] --> gate{許容範囲}\n  gate -->|範囲内| grow[対象を拡大] --> full[全体へ配信]\n  gate -->|超過| undo[旧版へ戻す] --> inspect[原因を確認]\n"
    },
    {
      "id": "dev-incident-triage",
      "name": "エラー増加の初動対応",
      "diagramType": "flowchart",
      "purpose": "アラートから影響範囲の確認、一次対応、復旧後の追跡までを辿る。",
      "source": "flowchart TB\n  alert[失敗率の通知] --> scope[影響範囲を確認]\n  scope --> latest{変更の影響を確認}\n  latest -->|あり| rollback[変更を戻す]\n  latest -->|なし| dep[依存先を確認]\n  rollback --> check[回復を計測]\n  dep --> check\n  check --> recovered{回復を確認}\n  recovered -->|確認済| report[時系列を記録]\n  recovered -->|継続中| escalate[当番へ引き継ぐ]\n"
    },
    {
      "id": "dev-restore-drill",
      "name": "バックアップ復元の演習",
      "diagramType": "flowchart",
      "purpose": "指定時刻を決め、隔離環境で基準バックアップと差分ログを復元する。整合性と所要時間を記録するまでを追う。",
      "source": "flowchart LR\n  %% zugumi: lanes=3 style=return\n  choose[復元点] --> target[隔離先作成]\n  target --> base[基準復元] --> logs[差分再生]\n  logs --> verify[検査]\n  verify --> report[記録]\n"
    },
    {
      "id": "dev-queue-pressure",
      "name": "キュー滞留の切り分け",
      "diagramType": "flowchart",
      "purpose": "滞留が増えたとき、流入増と依存先の遅延を区別して対処する。",
      "source": "flowchart TB\n  lag[滞留時間増加] --> rate[流入量を確認]\n  rate --> downstream{依存先の遅延}\n  downstream -->|通常| workers[ワーカーを増やす]\n  downstream -->|増加| limit[負荷を制限]\n  workers --> measure[滞留時間を再計測]\n  limit --> measure\n"
    },
    {
      "id": "dev-failover-state",
      "name": "待機系から復旧する状態",
      "diagramType": "stateDiagram-v2",
      "purpose": "主系の異常検知から待機系昇格、旧主系の再同期までの状態を示す。",
      "source": "stateDiagram-v2\n  state \"主系で運転\" as Primary\n  state \"書込を停止\" as Freeze\n  state \"待機系を昇格\" as Promote\n  state \"旧主系を再同期\" as Resync\n  [*] --> Primary\n  Primary --> Freeze: 異常を確認\n  Freeze --> Promote: 書込停止を確認\n  Promote --> Resync: 新主系が稼働\n  Resync --> Primary: 冗長化を回復\n"
    },
    {
      "id": "dev-invoice-context",
      "name": "請求と入金消込の責任範囲",
      "diagramType": "C4Context",
      "purpose": "経理担当、請求台帳、銀行の明細サービスの境界を示す。銀行は着金を報告し、差額の扱いは自社で決める。",
      "source": "C4Context\n  Person(staff, \"経理担当\", \"入金差額を確認\")\n  System(bill, \"請求台帳\", \"請求と消込を記録\")\n  System_Ext(bank, \"銀行明細\", \"着金情報を提供\")\n  Rel(staff, bill, \"差額を承認\")\n  Rel(bank, bill, \"入金を通知\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-telemetry-pipeline",
      "name": "収集点から指標とトレースを分ける",
      "diagramType": "architecture-beta",
      "purpose": "リクエストを処理するAPIから観測データを収集し、時系列の指標とリクエスト単位のトレースを別の保管先に送る。",
      "source": "architecture-beta\n  group app(server)[Service]\n  group ops(cloud)[Monitoring]\n  service api(server)[API] in app\n  service agent(server)[Collector] in ops\n  service stats(database)[Metrics] in ops\n  service traces(disk)[Traces] in ops\n  api:R -- L:agent\n  agent:T -- B:stats\n  agent:R -- L:traces\n"
    },
    {
      "id": "dev-config-snapshot",
      "name": "配布した設定を一括で切り替える",
      "diagramType": "flowchart",
      "purpose": "サーバーは新設定を一時領域で検証し、合格した版にまとめて切り替える。検証に失敗した場合は現行版で要求を受け続ける。",
      "source": "flowchart TB\n  issue[設定を発行] --> load[次の版を取得]\n  load --> valid{検証結果}\n  valid -->|正常| swap[参照先を交換]\n  valid -->|不正| keep[現行版を維持]\n  swap --> serve[要求を処理]\n  keep --> serve\n"
    },
    {
      "id": "dev-read-your-writes",
      "name": "更新直後の照会先を選ぶ",
      "diagramType": "flowchart",
      "purpose": "更新成功時に画面へ返した版を、次の取得要求にも添える。副系がその版に追いつくまでは主系で読み取る。",
      "source": "flowchart TB\n  read[版を指定して照会] --> fresh{副系の版}\n  fresh -->|到達済| replica[副系で読む]\n  fresh -->|到達前| primary[主系で読む]\n  replica --> result[結果を表示]\n  primary --> result\n"
    },
    {
      "id": "dev-upload-finalize",
      "name": "ファイル転送と登録確定を分ける",
      "diagramType": "sequenceDiagram",
      "purpose": "ファイル本体は保管庫へ直接送り、後続のAPIで登録を確定する。APIは払い出した転送先と事前に記録した期待サイズを使う。",
      "source": "sequenceDiagram\n  actor U as 画面\n  participant A as API\n  participant S as 保管庫\n  U->>A: 転送先を要求\n  A-->>U: 期限付きURL\n  U->>S: 原本を転送\n  U->>A: 登録を確定\n  A->>S: サイズを照合\n  alt 一致\n    A-->>U: 登録済み\n  else 不一致\n    A-->>U: 登録を拒否\n  end\n"
    },
    {
      "id": "dev-stream-resume",
      "name": "切断した購読を連番から再開",
      "diagramType": "sequenceDiagram",
      "purpose": "処理済みの連番を保存し、再接続時はその次から受け取る。イベントの効果と番号を同時に保存できる購読側を想定する。",
      "source": "sequenceDiagram\n  actor U as 表示端末\n  participant S as 配信元\n  U->>S: 41番の次を要求\n  S-->>U: 42番\n  U->>U: 適用と位置保存\n  Note over U,S: 通信が切断\n  U->>S: 42番の次を要求\n  S-->>U: 43番\n"
    },
    {
      "id": "dev-cursor-order",
      "name": "同じ時刻の行をまたぐページ取得",
      "diagramType": "sequenceDiagram",
      "purpose": "更新されない作成時刻とIDを降順で並べる。次ページでは、前ページの末尾の二値より小さい組を取得する。",
      "source": "sequenceDiagram\n  actor C as 一覧\n  participant A as API\n  participant D as DB\n  C->>A: 続きを要求\n  A->>D: 時刻とIDで絞る\n  D-->>A: 続きの二行\n  A-->>C: 行と次カーソル\n"
    },
    {
      "id": "dev-deadline-budget",
      "name": "残り時間で再試行を判断",
      "diagramType": "flowchart",
      "purpose": "再実行しても結果が変わらない照会を対象にする。呼出元の期限までに待機と次の要求を終えられる場合だけ再試行する。",
      "source": "flowchart TB\n  invoke[残り時間を渡す] --> answer{呼出結果}\n  answer -->|正常| ok[応答を返す]\n  answer -->|一時障害| room{次回の余裕}\n  room -->|あり| wait[待って再試行]\n  room -->|なし| fail[期限切れを返す]\n  wait --> invoke\n"
    },
    {
      "id": "dev-rounding-policy",
      "name": "通貨の丸めを請求規則に閉じる",
      "diagramType": "classDiagram",
      "purpose": "請求書が丸め契約を呼び、四捨五入と切り捨てを別の実装にする。端数処理のタイミングは請求書単位に固定する。",
      "source": "classDiagram\n  direction TB\n  class RoundRule {\n    <<interface>>\n    +apply(total) Money\n  }\n  Invoice ..> RoundRule : uses\n  HalfUp ..|> RoundRule\n  RoundDown ..|> RoundRule\n"
    },
    {
      "id": "dev-event-version-reader",
      "name": "旧イベントを現在の型に読む",
      "diagramType": "classDiagram",
      "purpose": "イベントに記録した版でデコーダーを選び、履歴の旧形式と現行形式を共通のイベント型へ戻す。",
      "source": "classDiagram\n  direction TB\n  class Decoder {\n    <<interface>>\n    +decode(raw) Event\n  }\n  Reader ..> Decoder : selects\n  DecoderV1 ..|> Decoder\n  DecoderV2 ..|> Decoder\n  Decoder ..> Event : returns\n"
    },
    {
      "id": "dev-circuit-probe",
      "name": "遮断後は試験要求だけを通す",
      "diagramType": "stateDiagram-v2",
      "purpose": "依存先で失敗が続くと要求を遮断する。待機後は一つの試験要求を通し、成功した場合に通常受付へ戻す。",
      "source": "stateDiagram-v2\n  state \"受付中\" as Closed\n  state \"遮断中\" as Open\n  state \"試験中\" as Probe\n  [*] --> Closed\n  Closed --> Open: 閾値超過\n  Open --> Probe: 待機終了\n  Probe --> Closed: 試験成功\n  Probe --> Open: 試験失敗\n"
    },
    {
      "id": "dev-hold-expiry",
      "name": "在庫の仮押さえと期限切れ",
      "diagramType": "stateDiagram-v2",
      "purpose": "仮押さえから販売確定または解放へ一度だけ進む。決済完了と期限切れが同時に届く場合も一方の遷移だけを確定する。",
      "source": "stateDiagram-v2\n  state \"仮押さえ\" as Hold\n  state \"販売確定\" as Sold\n  state \"引当解放\" as Free\n  [*] --> Hold\n  Hold --> Sold: 期限内に決済\n  Hold --> Free: 期限切れ\n  Hold --> Free: 利用者が取消\n  Sold --> [*]\n  Free --> [*]\n"
    },
    {
      "id": "dev-number-series",
      "name": "組織ごとに採番範囲を持つ",
      "diagramType": "erDiagram",
      "purpose": "組織に複数の採番範囲を設け、発行した番号は範囲IDとの組で一意にする。次回値の更新と発行記録の追加は同じ取引で確定する。",
      "source": "erDiagram\n  ORG ||--o{ SERIES : owns\n  SERIES ||--o{ ENTRY : issues\n  SERIES {\n    int id PK\n    int org_id FK\n    int next_no\n  }\n  ENTRY {\n    int series_id PK,FK\n    int number PK\n  }\n"
    },
    {
      "id": "dev-rules-at-decision",
      "name": "判定時に使った規則の版を残す",
      "diagramType": "erDiagram",
      "purpose": "各判定結果からその時点で採用した不変の規則版を参照する。後日規則を改訂しても、過去の採点条件を参照できる。",
      "source": "erDiagram\n  RULE ||--|{ VERSION : defines\n  VERSION ||--o{ RESULT : evaluates\n  VERSION {\n    int id PK\n    int rule_id FK\n  }\n  RESULT {\n    int id PK\n    int version_id FK\n    int score\n  }\n"
    },
    {
      "id": "dev-checkpoint-backfill",
      "name": "再開位置と補完結果を一緒に保存",
      "diagramType": "flowchart",
      "purpose": "不変の主キー順で対象範囲の終端まで補完する。一回分の更新と最終IDを同じトランザクションで確定し、その確定位置から次回の処理を再開する。",
      "source": "flowchart TB\n  read[進捗IDを読む] --> scan[次の行を取得]\n  scan --> exist{行あり}\n  exist -->|はい| patch[値を補完]\n  patch --> pos[進捗IDを更新]\n  pos --> seal[一緒に確定]\n  seal --> scan\n  exist -->|いいえ| done[補完を終了]\n"
    },
    {
      "id": "dev-late-event",
      "name": "遅着した売上を元の日に計上",
      "diagramType": "flowchart",
      "purpose": "受信時刻と売上の発生日を分ける。遅れて届いた通知でも発生日の集計を更新し、同じ取引の再送は一度だけ数える。",
      "source": "flowchart TB\n  arrive[売上を受信] --> seen{記録済み}\n  seen -->|はい| skip[重複を除外]\n  seen -->|いいえ| day[発生日を取得]\n  day --> append[取引を保存]\n  append --> sum[対象日を再集計]\n"
    },
    {
      "id": "dev-list-query-before",
      "name": "PRの変更前・担当者を個別に取得",
      "diagramType": "sequenceDiagram",
      "purpose": "一覧を取得した後、各文書について担当者の問い合わせを一回ずつ行う。件数が増えると問い合わせ回数も増える。",
      "source": "sequenceDiagram\n  participant A as 一覧API\n  participant D as DB\n  A->>D: 文書を取得\n  D-->>A: 文書の一覧\n  loop 文書ごと\n    A->>D: 担当者を照会\n    D-->>A: 担当者名\n  end\n"
    },
    {
      "id": "dev-list-query-after",
      "name": "PRの変更後・担当者をまとめて取得",
      "diagramType": "sequenceDiagram",
      "purpose": "文書一覧から重複しない担当者IDを集め、一回の追加問い合わせで対応表を取得する。文書の順番を保ち、担当者未設定の行も表示する。",
      "source": "sequenceDiagram\n  participant A as 一覧API\n  participant D as DB\n  A->>D: 文書を取得\n  D-->>A: 文書の一覧\n  opt IDあり\n    A->>D: IDで一括取得\n    D-->>A: 担当者一覧\n  end\n  A->>A: 元の順で結合\n"
    },
    {
      "id": "dev-flag-retirement",
      "name": "機能フラグを外すPRの順序",
      "diagramType": "flowchart",
      "purpose": "全組織の有効化後に旧経路の利用を計測し、参照するコードを配備対象から除いた後でフラグ設定を削除する。",
      "source": "flowchart TB\n  enable[全組織で有効] --> watch[旧分岐を計測]\n  watch --> quiet{旧経路の利用}\n  quiet -->|あり| keep[利用箇所を調査]\n  quiet -->|なし| code[旧分岐を削除]\n  code --> deploy[全台を更新]\n  deploy --> remove[設定を削除]\n"
    },
    {
      "id": "dev-stacked-changes",
      "name": "依存する二つのPRを順番に統合",
      "diagramType": "gitGraph",
      "purpose": "APIの契約変更を土台に画面の変更を作る。レビューを分け、APIの変更が統合された後で画面を統合する。",
      "source": "gitGraph\n  commit id: \"base\"\n  branch api\n  checkout api\n  commit id: \"contract\"\n  branch ui\n  checkout ui\n  commit id: \"screen\"\n  checkout main\n  merge api id: \"adopt\"\n  merge ui id: \"ship\"\n"
    },
    {
      "id": "dev-worker-drain",
      "name": "停止時に受付を止めて処理を引き継ぐ",
      "diagramType": "flowchart",
      "purpose": "ワーカーの入れ替え時に新規取得を停止する。処理が終わった分だけ成功を記録し、未完了分は取得期限を過ぎた後で別の担当が再開する。",
      "source": "flowchart TB\n  stop[停止を受信] --> pause[新規取得を停止]\n  pause --> check{猶予内に完了}\n  check -->|はい| ack[成功を記録]\n  check -->|いいえ| lease[期限後に再配信]\n  ack --> exit[停止完了]\n  lease --> retry[別の担当が再開]\n"
    },
    {
      "id": "dev-read-only-recovery",
      "name": "書込み停止から段階的に復帰",
      "diagramType": "stateDiagram-v2",
      "purpose": "保存先の障害中は更新リクエストを停止し、健全な複製への照会を維持する。主系の復旧後に書込みと読み戻しを試す。",
      "source": "stateDiagram-v2\n  state \"通常運転\" as Normal\n  state \"照会のみ\" as Reads\n  state \"書込試験\" as Trial\n  [*] --> Normal\n  Normal --> Reads: 保存障害\n  Reads --> Trial: 主系復旧\n  Trial --> Normal: 照合成功\n  Trial --> Reads: 照合失敗\n"
    },
    {
      "id": "dev-error-budget-alert",
      "name": "短期と長期のエラー率を組み合わせる",
      "diagramType": "flowchart",
      "purpose": "短期間と長期間の両方で失敗率が対応する閾値を超えたときだけ当番へ通知する。この例では一時的な揺れと、既に回復した障害をページ対象から外す。",
      "source": "flowchart TB\n  stats[失敗率を集計] --> short{直近五分}\n  short -->|閾値超過| long{直近一時間}\n  short -->|範囲内| log[記録のみ]\n  long -->|閾値超過| page[当番に通知]\n  long -->|範囲内| log\n"
    },
    {
      "id": "dev-fencing-token",
      "name": "古い担当から届いた更新を拒む",
      "diagramType": "sequenceDiagram",
      "purpose": "リースの期限切れ後に任命された担当は、より大きい世代番号を持つ。保存先は確定済みの最新世代より古い要求を拒否する。",
      "source": "sequenceDiagram\n  participant O as 旧担当\n  participant N as 新担当\n  participant D as 保存先\n  N->>D: 世代8で更新\n  D-->>N: 確定\n  O->>D: 世代7で更新\n  D-->>O: 古い世代を拒否\n"
    },
    {
      "id": "dev-release-window",
      "name": "移行期間と切替日",
      "diagramType": "gantt",
      "purpose": "互換版を先に出し、移行確認後に旧経路を止める。",
      "source": "gantt\n    title 受注APIの移行\n    dateFormat YYYY-MM-DD\n    axisFormat %m/%d\n    section サービス\n    互換版を配布 :v1, 2026-04-06, 2d\n    段階切替 :shift, after v1, 3d\n    section 運用\n    新旧を照合 :audit, 2026-04-08, 3d\n    旧経路を停止 :milestone, after audit, 0d\n"
    },
    {
      "id": "dev-incident-timeline",
      "name": "注文遅延の対応時系列",
      "diagramType": "timeline",
      "purpose": "遅延の検知から復旧までの判断を時刻順に振り返る。",
      "source": "timeline\n    title 注文遅延の対応\n    09時 : 遅延を検知\n         : 通知を確認\n    10時 : 投入量を制限\n    11時 : 滞留を解消\n         : 通常運用へ復帰\n"
    },
    {
      "id": "dev-pr-test-mix",
      "name": "PRで追加したテストの構成",
      "diagramType": "pie",
      "purpose": "追加した16件のテストを単体・結合・受入の件数で比較する。",
      "source": "pie showData\n    title 追加したテスト16件\n    \"単体\" : 9\n    \"結合\" : 5\n    \"受入\" : 2\n"
    },
    {
      "id": "dev-review-journey",
      "name": "変更レビューにかかる負担",
      "diagramType": "journey",
      "purpose": "実装者と査読者が変更理由の理解から解決確認へ進む体験を示す。",
      "source": "journey\n    title 変更レビューの体験\n    section 提出\n      変更理由を記録: 4: 実装者\n      差分を確認: 3: 査読者\n    section 修正\n      指摘を検討: 2: 実装者, 査読者\n      解決を確認: 5: 査読者\n"
    },
    {
      "id": "dev-design-review-map",
      "name": "設計レビューの確認範囲",
      "diagramType": "mindmap",
      "purpose": "保存時の整合性と運用上の回復を、設計レビューの二つの観点に分ける。",
      "source": "mindmap\n  root((設計レビュー))\n    データ\n      一意制約\n      同時更新\n    運用\n      監視\n      復旧手順\n"
    },
    {
      "id": "dev-recovery-requirements",
      "name": "復元要件と検証手段",
      "diagramType": "requirementDiagram",
      "purpose": "監査用バックアップの要件と、それを検証する試験を結び付ける。",
      "source": "requirementDiagram\n    requirement Restore {\n        id: R1\n        text: Restore the audit log\n        risk: high\n        verifymethod: test\n    }\n    element RestoreTest {\n        type: integration test\n    }\n    RestoreTest - verifies -> Restore\n"
    },
    {
      "id": "dev-review-priorities",
      "name": "PRで指摘する項目の優先度",
      "diagramType": "quadrantChart",
      "purpose": "変更の影響範囲と再発のしやすさにより、レビュー指摘の扱いを決める。",
      "source": "quadrantChart\n    x-axis 影響小 --> 影響大\n    y-axis 再発低 --> 再発高\n    quadrant-1 即時修正\n    quadrant-2 まとめて修正\n    quadrant-3 記録\n    quadrant-4 詳細を確認\n    権限判定: [0.78, 0.82]\n    表記ゆれ: [0.21, 0.26]\n    監査記録: [0.74, 0.29]\n"
    },
    {
      "id": "dev-queue-blocks",
      "name": "取り込み処理のブロック配置",
      "diagramType": "block-beta",
      "purpose": "APIとバッチの二つの入口が同じキューへ投入し、ワーカーが保存する。",
      "source": "block-beta\n    columns 3\n    api[\"API\"] q[\"キュー\"] run[\"ワーカー\"]\n    batch[\"バッチ\"] space store[(\"保存先\")]\n    api --> q\n    batch --> q\n    q --> run\n    run --> store\n"
    },
    {
      "id": "dev-order-containers",
      "name": "受注システムのコンテナ",
      "diagramType": "C4Container",
      "purpose": "店舗画面から届く注文を受付が検証し、注文台帳へ記録する。枠は受注システムの管理範囲を示す。",
      "source": "C4Container\n  System_Boundary(store, \"受注システム\") {\n    Container(web, \"注文受付\", \"Rails\", \"注文内容を検証\")\n    ContainerDb(db, \"注文台帳\", \"PostgreSQL\", \"受注履歴を保存\")\n  }\n  Container_Ext(shop, \"店舗画面\", \"ブラウザー\", \"店頭で入力\")\n  Rel(shop, web, \"注文を送信\")\n  Rel(web, db, \"受注を記録\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-order-components",
      "name": "注文APIの内部構成",
      "diagramType": "C4Component",
      "purpose": "受付処理、金額計算、注文保存の三つの責務と、API内での呼び出し方向を確認する。",
      "source": "C4Component\n  Container_Boundary(api, \"注文API\") {\n    Component(entry, \"受付処理\", \"Controller\", \"入力を検証\")\n    Component(total, \"金額計算\", \"Service\", \"税額を計算\")\n    Component(save, \"注文保存\", \"Repository\", \"伝票を登録\")\n  }\n  Rel(entry, total, \"合計を依頼\")\n  Rel(total, save, \"金額を渡す\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-invoice-dynamic",
      "name": "請求照会の呼び出し順",
      "diagramType": "C4Dynamic",
      "purpose": "店舗画面が請求APIを呼び、APIが請求台帳から残高を読む。番号は呼び出しの順番を示す。",
      "source": "C4Dynamic\n  Container(shop, \"店舗画面\", \"Web\", \"請求額を表示\")\n  Container(api, \"請求API\", \"Rails\", \"照会を受理\")\n  ContainerDb(db, \"請求台帳\", \"SQL\", \"請求額を保持\")\n  Rel(shop, api, \"請求を照会\")\n  Rel(api, db, \"残高を取得\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-store-deployment",
      "name": "店舗端末と本部への配置",
      "diagramType": "C4Deployment",
      "purpose": "店舗内の端末に精算画面を、本部に売上集計を配置し、拠点をまたぐ通信を示す。",
      "source": "C4Deployment\n  Deployment_Node(site, \"店舗内\", \"拠点\") {\n    Deployment_Node(edge, \"店頭端末\", \"Linux\") {\n      Container(pos, \"精算画面\", \"Web\", \"販売額を入力\")\n    }\n  }\n  Deployment_Node(office, \"本部\", \"クラウド\") {\n    Container(api, \"売上集計\", \"Rails\", \"日次売上を集計\")\n  }\n  Rel(pos, api, \"売上を送信\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-rate-limit-retry",
      "name": "待機しながら再取得するジョブ",
      "diagramType": "flowchart",
      "purpose": "取得制限で待機する自己ループと、処理失敗時の再試行を表す。",
      "source": "flowchart TB\n  waiting[待機中] --> quota{取得枠あり}\n  quota -->|あり| run[対象を処理]\n  quota -->|なし| waiting\n  waiting -->|定期確認| waiting\n  run -->|成功| done[完了を記録]\n  run -->|一時的な失敗| delay[次回時刻を予約]\n  delay --> waiting\n"
    },
    {
      "id": "dev-authorization-join",
      "name": "権限の三条件をまとめて判定",
      "diagramType": "flowchart",
      "purpose": "所属、操作権限、対象の公開範囲を確認して許可条件をまとめる。",
      "source": "flowchart TB\n  request[操作の要求] --> member[所属を確認]\n  request --> role[操作権限を確認]\n  request --> scope[公開範囲を確認]\n  member --> judge{すべて許可}\n  role --> judge\n  scope --> judge\n  judge -->|はい| execute[変更を実行]\n  judge -->|いいえ| deny[拒否を返す]\n  execute --> audit[監査記録]\n  deny --> audit\n"
    },
    {
      "id": "dev-nested-order-handoff",
      "name": "入れ子の境界をまたぐ注文確定",
      "diagramType": "flowchart",
      "purpose": "公開APIからアプリケーション層、保存トランザクション、通知ワーカーへ処理を渡す。",
      "source": "flowchart TB\n  client[店舗画面] --> entry\n  subgraph app[注文アプリケーション]\n    entry[注文を受理] --> check[入力を検証]\n    subgraph tx[保存トランザクション]\n      save[(注文台帳)] --> planned[(通知予定)]\n    end\n    check --> save\n    planned --> reply[注文番号を返す]\n  end\n  subgraph delivery[通知サービス]\n    worker[未送信を取得] --> send[通知を配信]\n  end\n  planned -.-> worker\n  reply --> client\n"
    },
    {
      "id": "dev-saga-compensation",
      "name": "在庫と決済の補償処理",
      "diagramType": "flowchart",
      "purpose": "注文処理の途中で失敗したとき、成立済みの操作を補償して終了する。",
      "source": "flowchart TB\n  stock[在庫を確保] --> charge[決済を予約]\n  charge --> ship[発送を依頼]\n  ship -->|受付済み| done[注文を確定]\n  charge -->|失敗| release[在庫を解放]\n  ship -->|失敗| refund[決済を取消]\n  refund --> release\n  release --> cancel[取消を確定]\n  refund -->|一時障害| retry[補償を再予約]\n  retry --> refund\n"
    },
    {
      "id": "dev-supplier-right-to-left",
      "name": "仕入先の確認を右から左へ進める",
      "diagramType": "flowchart",
      "purpose": "右から始め、二つの確認を合流させて発注し、変更があれば確認へ戻す。",
      "source": "flowchart RL\n  request[仕入依頼] --> price[価格を確認]\n  request --> delivery[納期を確認]\n  price --> approve{条件に合意}\n  delivery --> approve\n  approve -->|はい| order[発注を記録]\n  approve -->|条件を変更| revise[依頼を修正]\n  revise --> request\n  order --> notify[担当者に通知]\n"
    },
    {
      "id": "dev-japanese-review-labels",
      "name": "長い日本語の工程名を折り返す",
      "diagramType": "flowchart",
      "purpose": "改修の影響範囲と切替条件を、長い日本語の工程名や判断ラベルで記録する。",
      "source": "flowchart TB\n  audit[既存の取引を照合して差分を確認] --> review{差異の原因を説明できる}\n  review -->|説明できる| pilot[一部の組織に新版を適用]\n  review -->|追加の調査が必要| inspect[対象期間と更新履歴を再調査]\n  inspect --> audit\n  pilot --> observe[問い合わせと失敗率を継続観測]\n  observe --> final[すべての組織へ切替を確定]\n"
    },
    {
      "id": "dev-sequence-timeout-loop",
      "name": "決済の応答待ちと再照会",
      "diagramType": "sequenceDiagram",
      "purpose": "決済要求の応答が途切れたとき、同じ受付番号の状態を照会して結果を確定する。",
      "source": "sequenceDiagram\n  actor user as 購入者\n  participant api as 注文API\n  participant pay as 決済先\n  user->>api: 購入を確定\n  api->>pay: 同じ受付番号で決済を要求\n  alt 応答を受信\n    pay-->>api: 決済結果\n  else 応答が途切れる\n    loop 最大三回の再照会\n      api->>pay: 受付番号で状態を照会\n      pay-->>api: 処理中または確定済み\n    end\n  end\n  api-->>user: 確定した注文番号\n"
    },
    {
      "id": "dev-sequence-partial-batch",
      "name": "一括更新の途中に検証エラー",
      "diagramType": "sequenceDiagram",
      "purpose": "各行の更新結果を集め、不正な行を識別できる形で画面へ返す。",
      "source": "sequenceDiagram\n  participant ui as 管理画面\n  participant api as 一括更新API\n  participant db as 台帳\n  ui->>api: 複数行を送信\n  loop 各行を処理\n    api->>api: 入力を検証\n    alt 正常な入力\n      api->>db: 版を照合して更新\n      db-->>api: 更新後の版\n    else 検証エラー\n      api->>api: 行番号と理由を保持\n    end\n  end\n  api-->>ui: 行ごとの結果\n"
    },
    {
      "id": "dev-sequence-parallel-cache",
      "name": "並行照会とキャッシュの更新",
      "diagramType": "sequenceDiagram",
      "purpose": "二つの照会を並行実行し、結果を集めて表示用のキャッシュへ保存する。",
      "source": "sequenceDiagram\n  participant api as 集約API\n  participant stock as 在庫\n  participant price as 価格\n  participant cache as 表示キャッシュ\n  par 在庫の取得\n    api->>stock: 在庫を照会\n    stock-->>api: 利用可能数\n  and 価格の取得\n    api->>price: 適用価格を照会\n    price-->>api: 税込価格\n  end\n  api->>api: 結果を結合\n  api->>cache: 有効期限を付けて保存\n  cache-->>api: 保存完了\n"
    },
    {
      "id": "dev-class-policy-adapters",
      "name": "権限判定の契約と二つの実装",
      "diagramType": "classDiagram",
      "purpose": "権限判定の契約、組織別実装、管理者実装、利用側の依存を示す。",
      "source": "classDiagram\n  direction TB\n  class Policy {\n    <<interface>>\n    +allows(action) bool\n  }\n  class TeamPolicy {\n    +String teamId\n    +allows(action) bool\n  }\n  class AdminPolicy {\n    +allows(action) bool\n  }\n  class AccessService {\n    +authorize(action)\n  }\n  Policy <|.. TeamPolicy\n  Policy <|.. AdminPolicy\n  AccessService --> Policy : depends on\n"
    },
    {
      "id": "dev-class-version-history",
      "name": "文書の版と添付の所有関係",
      "diagramType": "classDiagram",
      "purpose": "文書が版を所有し、各版が添付を参照する関係と、添付の共通基底型を示す。",
      "source": "classDiagram\n  direction TB\n  class Document {\n    +String title\n    +publish(version)\n  }\n  class Revision {\n    +int number\n    +String body\n  }\n  class Attachment {\n    +String checksum\n    +int bytes\n  }\n  class ImageFile {\n    +int width\n    +int height\n  }\n  Document \"1\" *-- \"1..*\" Revision : versions\n  Revision \"0..*\" --> \"0..*\" Attachment : uses\n  Attachment <|-- ImageFile\n"
    },
    {
      "id": "dev-state-offline-sync",
      "name": "オフライン同期の内部状態",
      "diagramType": "stateDiagram-v2",
      "purpose": "接続中の内部状態で取得と反映を進め、切断すると再接続待ちへ遷移する。",
      "source": "stateDiagram-v2\n  [*] --> disconnected\n  state \"再接続待ち\" as disconnected\n  state \"同期中\" as connected {\n    [*] --> fetching\n    state \"差分を取得\" as fetching\n    state \"差分を反映\" as applying\n    fetching --> applying: 受信完了\n    applying --> fetching: 次の差分\n  }\n  disconnected --> connected: 接続を確立\n  connected --> disconnected: 接続が切れる\n  disconnected --> disconnected: 待機時間を延長\n"
    },
    {
      "id": "dev-state-approval-choice",
      "name": "二段階審査と差し戻し",
      "diagramType": "stateDiagram-v2",
      "purpose": "担当者による審査後に金額条件で分岐し、追加審査が必要な場合だけ管理者へ回す。",
      "source": "stateDiagram-v2\n  state \"編集中\" as draft\n  state \"担当者審査\" as review\n  state decision <<choice>>\n  state \"管理者審査\" as manager\n  state \"承認済み\" as approved\n  [*] --> draft\n  draft --> review: 提出\n  review --> decision: 審査を通過\n  decision --> approved: 基準額以下\n  decision --> manager: 基準額超過\n  manager --> approved: 承認\n  review --> draft: 修正依頼\n  manager --> draft: 再検討\n  approved --> [*]\n"
    },
    {
      "id": "dev-er-role-assignment",
      "name": "所属に対する役割の割当",
      "diagramType": "erDiagram",
      "purpose": "組織ごとの所属に複数の役割を割り当て、一意な割当行を保持する。",
      "source": "erDiagram\n  TEAM ||--o{ MEMBERSHIP : contains\n  PERSON ||--o{ MEMBERSHIP : joins\n  MEMBERSHIP ||--o{ ASSIGNMENT : receives\n  ROLE ||--o{ ASSIGNMENT : grants\n  MEMBERSHIP {\n    int id PK\n    int team_id FK\n    int person_id FK\n  }\n  ASSIGNMENT {\n    int membership_id PK, FK\n    int role_id PK, FK\n    datetime granted_at\n  }\n  ROLE {\n    int id PK\n    string code UK\n  }\n"
    },
    {
      "id": "dev-er-invoice-adjustments",
      "name": "請求と訂正を別の記録に残す",
      "diagramType": "erDiagram",
      "purpose": "請求を確定した後の訂正を別表に記録し、元の請求行を参照できるようにする。",
      "source": "erDiagram\n  ACCOUNT ||--o{ INVOICE : receives\n  INVOICE ||--|{ INVOICE_LINE : includes\n  INVOICE_LINE ||--o{ ADJUSTMENT : corrects\n  INVOICE {\n    int id PK\n    int account_id FK\n    date issued_on\n  }\n  INVOICE_LINE {\n    int id PK\n    int invoice_id FK\n    int amount\n  }\n  ADJUSTMENT {\n    int id PK\n    int invoice_line_id FK\n    int difference\n    string reason\n  }\n"
    },
    {
      "id": "dev-architecture-replica",
      "name": "読取専用の複製先を持つ配置",
      "diagramType": "architecture-beta",
      "purpose": "書込みAPIは正本を更新し、読取りAPIは複製先から参照する。",
      "source": "architecture-beta\n  group app(server)[Application]\n  group data(database)[Data]\n  service write(server)[WriteAPI] in app\n  service read(server)[ReadAPI] in app\n  service primary(database)[Primary] in data\n  service replica(database)[Replica] in data\n  write:R --> L:primary\n  read:R --> L:replica\n  primary:B --> T:replica\n"
    },
    {
      "id": "dev-c4-calendar-context",
      "name": "予約と外部カレンダーの関係",
      "diagramType": "C4Context",
      "purpose": "予約担当者と顧客、予約台帳、外部カレンダーの責任範囲を示す。",
      "source": "C4Context\n  Person(staff, \"予約担当者\", \"予約枠を管理\")\n  Person(customer, \"来店者\", \"予約を申込\")\n  System(booking, \"予約台帳\", \"受付と空き枠を管理\")\n  System_Ext(calendar, \"外部カレンダー\", \"予定を共有\")\n  Rel(staff, booking, \"予約枠を登録\")\n  Rel(customer, booking, \"予約を申込\")\n  Rel(booking, calendar, \"確定予定を送信\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-c4-search-containers",
      "name": "検索索引を更新するコンテナ",
      "diagramType": "C4Container",
      "purpose": "正本、索引作成ワーカー、検索索引、照会APIを分け、更新と検索の経路を示す。",
      "source": "C4Container\n  System_Boundary(search, \"文書検索システム\") {\n    ContainerDb(db, \"文書台帳\", \"SQL\", \"原本の情報を保持\")\n    Container(worker, \"索引作成\", \"Worker\", \"更新差分を反映\")\n    ContainerDb(index, \"検索索引\", \"Search\", \"検索用に整形\")\n    Container(api, \"照会API\", \"Web\", \"検索条件を受理\")\n  }\n  Rel(db, worker, \"更新差分\")\n  Rel(worker, index, \"索引を更新\")\n  Rel(api, index, \"検索を実行\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-c4-validation-components",
      "name": "入力検証と権限判定の部品",
      "diagramType": "C4Component",
      "purpose": "受付処理が入力規則と権限判定を利用し、両方を通った要求を保存する。",
      "source": "C4Component\n  Container_Boundary(app, \"更新API\") {\n    Component(entry, \"受付処理\", \"Controller\", \"変更要求を受理\")\n    Component(rules, \"入力規則\", \"Validator\", \"値を照合\")\n    Component(policy, \"権限判定\", \"Policy\", \"操作を許可\")\n    Component(save, \"変更保存\", \"Repository\", \"版を更新\")\n  }\n  Rel(entry, rules, \"入力を確認\")\n  Rel(entry, policy, \"権限を確認\")\n  Rel(entry, save, \"更新を依頼\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-c4-reservation-dynamic",
      "name": "在庫仮押さえの呼出順",
      "diagramType": "C4Dynamic",
      "purpose": "The three calls retain their source order, labels, endpoints and arrowheads even when the first and third calls share a source and target. Distinct ports and measured captions keep the bounded dynamic diagram readable on A4 and A5. Authored row configuration is preserved; unsupported relation styles retain a source-preserving refusal.",
      "source": "C4Dynamic\n  Container(api, \"注文API\", \"Web\", \"注文を受理\")\n  Container(stock, \"在庫管理\", \"Service\", \"仮押さえを保持\")\n  Container(pay, \"決済窓口\", \"Adapter\", \"決済を予約\")\n  Rel(api, stock, \"在庫を仮押さえ\")\n  Rel(api, pay, \"決済を予約\")\n  Rel(api, stock, \"在庫を確定\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-c4-zone-deployment",
      "name": "二つの拠点から集計へ接続",
      "diagramType": "C4Deployment",
      "purpose": "店舗ごとの端末を別の配置境界に置き、共通の集計サービスへ送信する。",
      "source": "C4Deployment\n  Deployment_Node(east, \"東店\", \"店舗\") {\n    Container(eastPos, \"東店端末\", \"Web\", \"販売を記録\")\n  }\n  Deployment_Node(west, \"西店\", \"店舗\") {\n    Container(westPos, \"西店端末\", \"Web\", \"販売を記録\")\n  }\n  Deployment_Node(cloud, \"本部\", \"Cloud\") {\n    Container(total, \"日次集計\", \"Service\", \"売上を集約\")\n  }\n  Rel(eastPos, total, \"東店の売上\")\n  Rel(westPos, total, \"西店の売上\")\n  UpdateLayoutConfig($c4ShapeInRow=\"1\", $c4BoundaryInRow=\"1\")\n"
    },
    {
      "id": "dev-block-batch-fanout",
      "name": "二つのワーカーへ処理を分配",
      "diagramType": "block-beta",
      "purpose": "キューから並行する二つの処理へ分配し、それぞれ結果を同じ保管先へ保存する。",
      "source": "block-beta\n  columns 3\n  intake[\"受付\"] queue[\"キュー\"] space\n  space workerA[\"変換\"] workerB[\"照合\"]\n  space store[(\"保管先\")]:2\n  intake --> queue\n  queue --> workerA\n  queue --> workerB\n  workerA --> store\n  workerB --> store\n"
    },
    {
      "id": "dev-git-two-release-fixes",
      "name": "並行する修正を順番に配布",
      "diagramType": "gitGraph",
      "purpose": "二つの修正ブランチを別々に検証し、順番に統合して配布タグを付ける。",
      "source": "gitGraph\n  commit id: \"base\"\n  branch fix-a\n  commit id: \"repair-a\"\n  checkout main\n  branch fix-b\n  commit id: \"repair-b\"\n  checkout main\n  merge fix-a tag: \"release-1\"\n  merge fix-b tag: \"release-2\"\n"
    },
    {
      "id": "dev-gantt-parallel-migration",
      "name": "データ補完と画面移行を並行する",
      "diagramType": "gantt",
      "purpose": "互換APIの配布後にデータ補完と画面移行を進め、照合後に旧経路を停止する。",
      "source": "gantt\n  title 互換期間を持つ移行\n  dateFormat YYYY-MM-DD\n  axisFormat %m/%d\n  section データ\n  互換APIを配布 :api, 2026-04-06, 2d\n  データ補完 :backfill, after api, 4d\n  section 画面\n  新画面を試験 :ui, 2026-04-08, 3d\n  全体へ展開 :rollout, after ui, 2d\n  section 照合\n  更新結果を照合 :check, after backfill, 2d\n  旧経路を停止 :milestone, after check, 0d\n"
    },
    {
      "id": "dev-timeline-three-phase-incident",
      "name": "障害の検知から復旧確認まで",
      "diagramType": "timeline",
      "purpose": "検知、緩和、復旧の各段階で行った操作と観測結果を対応付ける。",
      "source": "timeline\n  title 配信遅延の復旧\n  section 検知\n    10時05分 : 遅延を検知 : 担当者が確認\n  section 緩和\n    10時15分 : 投入量を制限 : 処理枠を追加\n  section 復旧\n    10時40分 : 滞留を解消 : 復旧を確認\n"
    },
    {
      "id": "dev-pie-review-tests",
      "name": "変更箇所ごとのテスト内訳",
      "diagramType": "pie",
      "purpose": "一つの変更に追加したテストを五つの観点に分けて数える。",
      "source": "pie showData\n  title 追加テスト24件\n  \"正常系\" : 10\n  \"境界値\" : 5\n  \"権限\" : 4\n  \"失敗時\" : 3\n  \"同時更新\" : 2\n"
    },
    {
      "id": "dev-journey-oncall-handoff",
      "name": "障害対応を次の担当へ引き継ぐ",
      "diagramType": "journey",
      "purpose": "当番が観測結果を記録し、次の担当が残作業を確認して対応を引き継ぐ。",
      "source": "journey\n  title 障害対応の引き継ぎ\n  section 状況整理\n    観測を記録: 3: 当番\n    対応済みを整理: 4: 当番\n  section 引き継ぎ\n    残作業を確認: 2: 当番, 次担当\n    次の操作に合意: 4: 当番, 次担当\n    監視を継続: 5: 次担当\n"
    },
    {
      "id": "dev-mindmap-release-criteria",
      "name": "配布判断で確認する三つの観点",
      "diagramType": "mindmap",
      "purpose": "互換性、運用、データの観点から配布前に確認する項目を整理する。",
      "source": "mindmap\n  root((配布判断))\n    互換性\n      旧クライアント\n      保存済みデータ\n    運用\n      監視項目\n      復旧手順\n    データ\n      一意制約\n      再開位置\n"
    },
    {
      "id": "dev-requirements-audit-trace",
      "name": "監査要件と試験の対応",
      "diagramType": "requirementDiagram",
      "purpose": "監査記録の要件と復元要件を分け、どの試験で確認するかを結ぶ。",
      "source": "requirementDiagram\n  requirement Audit {\n    id: R1\n    text: Record every accepted change\n    risk: high\n    verifymethod: test\n  }\n  requirement Restore {\n    id: R2\n    text: Restore accepted records\n    risk: high\n    verifymethod: test\n  }\n  element AuditTest {\n    type: integration test\n  }\n  element RestoreTest {\n    type: recovery test\n  }\n  AuditTest - verifies -> Audit\n  RestoreTest - verifies -> Restore\n  Restore - derives -> Audit\n"
    },
    {
      "id": "dev-quadrant-review-risk",
      "name": "修正候補の影響と発生頻度",
      "diagramType": "quadrantChart",
      "purpose": "五つの指摘を影響と発生頻度で比較し、優先して調査する項目を確認する。",
      "source": "quadrantChart\n  x-axis 影響小 --> 影響大\n  y-axis 発生まれ --> 発生多い\n  quadrant-1 優先対応\n  quadrant-2 計画修正\n  quadrant-3 経過観察\n  quadrant-4 原因調査\n  保存失敗: [0.79, 0.82]\n  遅延: [0.56, 0.66]\n  表記ゆれ: [0.18, 0.78]\n  操作案内: [0.27, 0.25]\n  再送漏れ: [0.76, 0.22]\n"
    },
    {
      "id": "dev-sequence-long-checkout",
      "name": "長い参加者名で注文を確定",
      "diagramType": "sequenceDiagram",
      "purpose": "購入画面、注文API、決済アダプターの長い参加者名と、長い要求・応答文を記録する。",
      "source": "sequenceDiagram\nparticipant U as 購入手続き画面を表示している利用者\nparticipant A as 注文受付と在庫引当を担当するAPI\nparticipant P as 外部決済サービスへの接続アダプター\nU->>A: 注文内容と配送先住所を入力して購入を確定する\nactivate A\nA->>P: 冪等性キーを付けて決済の承認処理を要求する\nP-->>A: 決済取引識別子と承認された決済金額を返却する\nA-->>U: 注文番号と配送予定日を表示する\n deactivate A\n"
    },
    {
      "id": "dev-sequence-long-note",
      "name": "長い注記と支払方法の分岐",
      "diagramType": "sequenceDiagram",
      "purpose": "全参加者にまたがる注意書きと、決済が拒否された場合の案内を記録する。",
      "source": "sequenceDiagram\nparticipant U as 注文者\nparticipant A as 注文API\nparticipant P as 決済サービス\nNote over U,P: 支払い結果を確認できない場合には同じ冪等性キーを使用して再照会する\nU->>A: 注文を確定\nalt 決済が成功する\nA->>P: 支払いを承認\nP-->>A: 承認済み\nelse 支払額が利用上限を超過している\nP-->>A: 利用上限を通知\nA-->>U: 別の支払い方法を案内\nend\n"
    },
    {
      "id": "dev-gantt-long-migration",
      "name": "長い作業名で段階的なデータ移行",
      "diagramType": "gantt",
      "purpose": "事前照合、利用者への通知、移行、総合確認の依存と期間を示す。",
      "source": "gantt\n title 注文管理システムの段階的なデータ移行\n dateFormat YYYY-MM-DD\n section 事前確認と準備\n  既存の注文と顧客データの関係を照合する :a1, 2026-12-01, 3d\n  利用者に停止予定と影響する機能を通知する :a2, after a1, 2d\n section 本番反映\n  新しい注文管理テーブルへデータを移行する :b1, after a2, 3d\n  注文から配送までの処理を総合的に確認する :b2, after b1, 2d\n"
    },
    {
      "id": "dev-c4-long-description",
      "name": "詳しい責務を書く注文コンテナ図",
      "diagramType": "C4Container",
      "purpose": "利用者、購入画面、注文API、保存先の責務を日本語の説明文で記録する。",
      "source": "C4Container\nPerson(customer, \"購入を希望するお客様\", \"購入したい商品と配送先を入力する利用者\")\nSystem_Boundary(shop, \"商品販売と注文管理を担当する電子商取引システム\") {\n Container(web, \"購入手続き画面\", \"Vue / TypeScript\", \"カートの内容と配送先と支払い方法を確認して注文を確定する\")\n Container(api, \"注文受付API\", \"Ruby / Rails\", \"注文情報を検証して在庫を引き当て支払いの承認を処理する\")\n ContainerDb(db, \"注文保存データベース\", \"MySQL\", \"確定した注文と明細と状態変更履歴を永続化する\")\n}\nRel(customer, web, \"購入する商品を選択して配送先を登録する\")\nRel(web, api, \"注文を確定するための申請を送信する\", \"HTTPS\")\nRel(api, db, \"注文と配送予定をトランザクション内で保存する\", \"SQL\")\n"
    },
    {
      "id": "dev-timeline-multiple-events",
      "name": "複数の時点と作業が続く障害対応",
      "diagramType": "timeline",
      "purpose": "同じ対応段階の二つの時点に複数の作業を置き、通常配信へ戻すまでの順序を示す。",
      "source": "timeline\n  title 通知障害の対応\n  section 初動\n    10時00分 : 通知が遅延 : 配信先を照合 : 担当者を招集\n    10時10分 : 再送を開始 : 到達を確認\n  section 復旧\n    10時30分 : 通常配信へ戻す : 監視を継続\n"
    },
    {
      "id": "dev-er-long-comments",
      "name": "注文の長い属性名と日本語コメント",
      "diagramType": "erDiagram",
      "purpose": "注文・注文明細・購入者の属性名、PK/FKと説明を省略せずに表す。",
      "source": "erDiagram\nORDER ||--|{ ORDER_ITEM : \"一つ以上の注文明細を保持する\"\nORDER }o--|| CUSTOMER : \"購入した利用者を参照する\"\nORDER {\n string orderIdentifier PK \"外部に通知する注文識別子\"\n string paymentTransactionIdentifier \"外部決済サービスの取引識別子\"\n datetime expectedDeliveryScheduledAt \"配送予定日時\"\n}\nORDER_ITEM {\n string orderItemIdentifier PK \"注文明細識別子\"\n string productIdentifier FK \"購入した商品識別子\"\n}\nCUSTOMER {\n string customerIdentifier PK \"購入者識別子\"\n}"
    },
    {
      "id": "dev-class-authorization-lr-preserve",
      "name": "認可要求から判定を生成・指定方向を維持",
      "diagramType": "classDiagram",
      "purpose": "要求、ポリシー、判定結果の責務を三つのクラスに分ける。",
      "source": "classDiagram\n direction LR\n class AccessRequest {\n  +String subjectIdentifier\n  +String resourceIdentifier\n }\n class PermissionPolicy {\n  +String policyIdentifier\n  +evaluate(request) Decision\n }\n class PolicyDecision {\n  +Boolean permitted\n  +String reasonCode\n }\n AccessRequest --> PermissionPolicy : evaluates\n PermissionPolicy --> PolicyDecision : returns\n"
    },
    {
      "id": "dev-class-authorization-lr-auto",
      "name": "認可要求から判定を生成・向きの比較を許可",
      "diagramType": "classDiagram",
      "purpose": "要求、ポリシー、判定結果の責務を三つのクラスに分ける。",
      "source": "classDiagram\n  %% zugumi: orientation=auto\n direction LR\n class AccessRequest {\n  +String subjectIdentifier\n  +String resourceIdentifier\n }\n class PermissionPolicy {\n  +String policyIdentifier\n  +evaluate(request) Decision\n }\n class PolicyDecision {\n  +Boolean permitted\n  +String reasonCode\n }\n AccessRequest --> PermissionPolicy : evaluates\n PermissionPolicy --> PolicyDecision : returns\n"
    },
    {
      "id": "dev-class-accounting-rl-preserve",
      "name": "請求訂正を会計記録へ反映・指定方向を維持",
      "diagramType": "classDiagram",
      "purpose": "確定済み請求を変更せず、訂正記録と会計仕訳を関連付ける。",
      "source": "classDiagram\n direction RL\n class InvoiceRecord {\n  +String invoiceNumber\n  +Integer amountInYen\n }\n class AdjustmentRecord {\n  +String correctionReason\n  +Integer differenceInYen\n }\n class AccountingEntry {\n  +String accountingPeriod\n  +postToLedger() Boolean\n }\n InvoiceRecord \"1\" o-- \"0..*\" AdjustmentRecord : corrections\n AdjustmentRecord \"1\" --> \"1\" AccountingEntry : posts\n"
    },
    {
      "id": "dev-class-accounting-rl-auto",
      "name": "請求訂正を会計記録へ反映・向きの比較を許可",
      "diagramType": "classDiagram",
      "purpose": "確定済み請求を変更せず、訂正記録と会計仕訳を関連付ける。",
      "source": "classDiagram\n  %% zugumi: orientation=auto\n direction RL\n class InvoiceRecord {\n  +String invoiceNumber\n  +Integer amountInYen\n }\n class AdjustmentRecord {\n  +String correctionReason\n  +Integer differenceInYen\n }\n class AccountingEntry {\n  +String accountingPeriod\n  +postToLedger() Boolean\n }\n InvoiceRecord \"1\" o-- \"0..*\" AdjustmentRecord : corrections\n AdjustmentRecord \"1\" --> \"1\" AccountingEntry : posts\n"
    },
    {
      "id": "dev-class-payment-port-lr-preserve",
      "name": "決済契約と実装の差し替え・指定方向を維持",
      "diagramType": "classDiagram",
      "purpose": "購入処理を決済事業者から分離し、契約を介して依存する。",
      "source": "classDiagram\n direction LR\n class CheckoutService {\n  +completePayment() Receipt\n }\n class PaymentGateway {\n  <<interface>>\n  +authorize(amount) Result\n }\n class BankGateway {\n  +String merchantIdentifier\n  +authorize(amount) Result\n }\n CheckoutService ..> PaymentGateway : depends\n PaymentGateway <|.. BankGateway : implements\n"
    },
    {
      "id": "dev-class-payment-port-lr-auto",
      "name": "決済契約と実装の差し替え・向きの比較を許可",
      "diagramType": "classDiagram",
      "purpose": "購入処理を決済事業者から分離し、契約を介して依存する。",
      "source": "classDiagram\n  %% zugumi: orientation=auto\n direction LR\n class CheckoutService {\n  +completePayment() Receipt\n }\n class PaymentGateway {\n  <<interface>>\n  +authorize(amount) Result\n }\n class BankGateway {\n  +String merchantIdentifier\n  +authorize(amount) Result\n }\n CheckoutService ..> PaymentGateway : depends\n PaymentGateway <|.. BankGateway : implements\n"
    },
    {
      "id": "dev-state-review-lr-preserve",
      "name": "審査から公開までの状態・指定方向を維持",
      "diagramType": "stateDiagram-v2",
      "purpose": "審査の差し戻しを含め、原稿の受付から公開までを示す。",
      "source": "stateDiagram-v2\n direction LR\n state \"編集内容を確認中\" as Review\n state \"公開の承認待ち\" as Approval\n state \"公開済みの原稿\" as Published\n [*] --> Review\n Review --> Approval : 内容の確認が完了\n Approval --> Review : 修正箇所を差し戻す\n Approval --> Published : 担当者が承認\n Published --> [*]\n"
    },
    {
      "id": "dev-state-review-lr-auto",
      "name": "審査から公開までの状態・向きの比較を許可",
      "diagramType": "stateDiagram-v2",
      "purpose": "審査の差し戻しを含め、原稿の受付から公開までを示す。",
      "source": "stateDiagram-v2\n  %% zugumi: orientation=auto\n direction LR\n state \"編集内容を確認中\" as Review\n state \"公開の承認待ち\" as Approval\n state \"公開済みの原稿\" as Published\n [*] --> Review\n Review --> Approval : 内容の確認が完了\n Approval --> Review : 修正箇所を差し戻す\n Approval --> Published : 担当者が承認\n Published --> [*]\n"
    },
    {
      "id": "dev-state-inventory-rl-preserve",
      "name": "在庫確保の期限と確定・指定方向を維持",
      "diagramType": "stateDiagram-v2",
      "purpose": "仮押さえの期限切れと支払い成功による確定を区別する。",
      "source": "stateDiagram-v2\n direction RL\n state \"在庫の仮押さえ\" as Reserved\n state \"注文の確定済み\" as Committed\n state \"在庫の解放済み\" as Released\n [*] --> Reserved\n Reserved --> Committed : 支払いの承認を受信\n Reserved --> Released : 有効期限を超過\n Released --> [*]\n Committed --> [*]\n"
    },
    {
      "id": "dev-state-inventory-rl-auto",
      "name": "在庫確保の期限と確定・向きの比較を許可",
      "diagramType": "stateDiagram-v2",
      "purpose": "仮押さえの期限切れと支払い成功による確定を区別する。",
      "source": "stateDiagram-v2\n  %% zugumi: orientation=auto\n direction RL\n state \"在庫の仮押さえ\" as Reserved\n state \"注文の確定済み\" as Committed\n state \"在庫の解放済み\" as Released\n [*] --> Reserved\n Reserved --> Committed : 支払いの承認を受信\n Reserved --> Released : 有効期限を超過\n Released --> [*]\n Committed --> [*]\n"
    },
    {
      "id": "dev-er-audit-lr-preserve",
      "name": "操作の実行者と監査記録・指定方向を維持",
      "diagramType": "erDiagram",
      "purpose": "実行者、操作記録、変更対象を別の表として保存する。",
      "source": "erDiagram\n direction LR\n OPERATOR ||--o{ AUDIT_EVENT : executes\n AUDIT_EVENT }o--|| DOCUMENT : targets\n OPERATOR {\n  string operatorIdentifier PK\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber\n }\n"
    },
    {
      "id": "dev-er-audit-lr-auto",
      "name": "操作の実行者と監査記録・向きの比較を許可",
      "diagramType": "erDiagram",
      "purpose": "実行者、操作記録、変更対象を別の表として保存する。",
      "source": "erDiagram\n  %% zugumi: orientation=auto\n direction LR\n OPERATOR ||--o{ AUDIT_EVENT : executes\n AUDIT_EVENT }o--|| DOCUMENT : targets\n OPERATOR {\n  string operatorIdentifier PK\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber\n }\n"
    },
    {
      "id": "dev-er-fulfillment-lr-preserve",
      "name": "出荷単位と配送追跡・指定方向を維持",
      "diagramType": "erDiagram",
      "purpose": "注文に対する複数の出荷と、それぞれの追跡記録を管理する。",
      "source": "erDiagram\n direction LR\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER {\n  string customerIdentifier PK\n }\n PURCHASE {\n  string purchaseIdentifier PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-er-fulfillment-lr-auto",
      "name": "出荷単位と配送追跡・向きの比較を許可",
      "diagramType": "erDiagram",
      "purpose": "注文に対する複数の出荷と、それぞれの追跡記録を管理する。",
      "source": "erDiagram\n  %% zugumi: orientation=auto\n direction LR\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER {\n  string customerIdentifier PK\n }\n PURCHASE {\n  string purchaseIdentifier PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-sequence-five-stage",
      "name": "五つの担当をまたぐ注文確認",
      "diagramType": "sequenceDiagram",
      "purpose": "受付、在庫、決済、配送の確認結果を元の利用者へ返す。",
      "source": "sequenceDiagram\n participant U as 注文内容を入力する利用者\n participant A as 注文受付を担当するAPI\n participant I as 在庫を確保するサービス\n participant P as 決済の承認を行うサービス\n participant D as 配送予定を決めるサービス\n U->>A: 商品と配送先を確認して注文を送信\n A->>I: 注文数量を仮押さえ\n I-->>A: 在庫の確保結果\n A->>P: 同じ取引番号で決済を承認\n P-->>A: 承認した金額と取引番号\n A->>D: 出荷可能日から配送予定を取得\n D-->>A: 配送予定日時\n A-->>U: 注文の確定結果と配送予定を表示\n"
    },
    {
      "id": "dev-sequence-eight-handoff",
      "name": "八つの担当を通る配布承認",
      "diagramType": "sequenceDiagram",
      "purpose": "変更の配布判断を複数の担当へ順に渡し、最後に実施者へ承認を返す。",
      "source": "sequenceDiagram\n participant A as 開発\n participant B as 試験\n participant C as 保安\n participant D as 運用\n participant E as 広報\n participant F as 支援\n participant G as 承認\n participant H as 配布\n A->>B: 検証を依頼\n B->>C: 確認結果を提出\n C->>D: 対策を連絡\n D->>E: 作業時間を通知\n E->>F: 案内内容を共有\n F->>G: 問合せ対応を確認\n G->>H: 配布を承認\n H-->>A: 実施結果を報告\n"
    },
    {
      "id": "dev-sequence-parallel-five",
      "name": "並行照会と取消判断",
      "diagramType": "sequenceDiagram",
      "purpose": "二つの照会を並行し、不成立の場合には予約を取り消す。",
      "source": "sequenceDiagram\n participant U as 利用者\n participant A as 受付API\n participant I as 在庫\n participant P as 決済\n participant N as 通知\n U->>A: 注文を依頼\n par 在庫の確保\n A->>I: 在庫を仮押さえ\n I-->>A: 在庫結果\n and 支払いの承認\n A->>P: 決済を予約\n P-->>A: 支払結果\n end\n alt 両方が成功\n A->>N: 注文の確定を通知\n else いずれかが失敗\n A->>I: 仮押さえを解除\n A->>P: 予約を取消\n end\n A-->>U: 最終結果を表示\n"
    },
    {
      "id": "dev-c4-authenticated-read",
      "name": "認証後に監査付きで文書を読む",
      "diagramType": "C4Container",
      "purpose": "文書APIから権限判定と監査記録へ接続し、操作と転送方式を併記する。",
      "source": "C4Container\n Person(user, \"文書を閲覧する担当者\", \"所属組織の文書だけを参照する\")\n System_Boundary(domain, \"組織別の文書管理\") {\n  Container(api, \"文書照会API\", \"Ruby / Rails\", \"利用者と対象文書を照合する\")\n  Container(auth, \"権限判定サービス\", \"Policy Engine\", \"組織と役割から許可を決める\")\n  ContainerDb(audit, \"操作監査台帳\", \"SQL\", \"実行者と対象と結果を保存する\")\n }\n Rel(user, api, \"認証済みの利用者として対象文書の内容を要求する\", \"HTTPS / JSON\")\n Rel(api, auth, \"要求された文書に対する閲覧権限を照会する\", \"HTTP / Policy API\")\n Rel(api, audit, \"照会の実行者と対象文書と判定結果を記録する\", \"SQL / Transaction\")\n"
    },
    {
      "id": "dev-c4-regional-backup",
      "name": "拠点ごとの記録を共通保管先へ送る",
      "diagramType": "C4Deployment",
      "purpose": "二つの拠点から共通の保管先へ、異なる保管方式で記録を送る。",
      "source": "C4Deployment\n Deployment_Node(east, \"東日本の拠点\", \"Region\") {\n  Container(eastlog, \"東日本の記録収集\", \"Agent\", \"障害調査用の記録をまとめる\")\n }\n Deployment_Node(west, \"西日本の拠点\", \"Region\") {\n  Container(westlog, \"西日本の記録収集\", \"Agent\", \"別拠点の記録をまとめる\")\n }\n Deployment_Node(store, \"共通の保管領域\", \"Cloud\") {\n  ContainerDb(archive, \"監査記録アーカイブ\", \"Object Storage\", \"保存期限まで変更を防止する\")\n }\n Rel(eastlog, archive, \"署名済みの記録を日時ごとの単位で保管する\", \"HTTPS / Object API\")\n Rel(westlog, archive, \"暗号化した記録を再送可能な単位で保管する\", \"HTTPS / Multipart\")\n"
    },
    {
      "id": "dev-c4-author-position",
      "name": "作者指定の接続名位置を保持",
      "diagramType": "C4Container",
      "purpose": "A bounded spacing candidate keeps the authored caption offset and compares a one-column arrangement when no row layout was specified. Both A4 and A5 retain the complete labels, endpoint ownership, arrowheads and physical type while removing the measured caption/node contacts.",
      "source": "C4Container\n Container(api, \"受付API\", \"Web\", \"入力を受け付ける\")\n ContainerDb(db, \"受付台帳\", \"SQL\", \"要求を保存する\")\n Rel(api, db, \"受付内容を取引単位で保存する\", \"SQL\")\n UpdateRelStyle(api, db, $offsetX=\"12\", $offsetY=\"-24\")\n"
    },
    {
      "id": "dev-class-signature-paragraph",
      "name": "長いメソッド署名を省略せずに表示",
      "diagramType": "classDiagram",
      "purpose": "配送日時を計算する契約と、複数の入力を取る実装を示す。",
      "source": "classDiagram\n direction TB\n class DeliverySchedulePolicy {\n  <<interface>>\n  +calculateEstimatedDeliveryDate(orderIdentifier, warehouseIdentifier, destinationPostalCode) DeliverySchedule\n }\n class RegionalDeliverySchedulePolicy {\n  +String defaultWarehouseIdentifier\n  +calculateEstimatedDeliveryDate(orderIdentifier, warehouseIdentifier, destinationPostalCode) DeliverySchedule\n }\n DeliverySchedulePolicy <|.. RegionalDeliverySchedulePolicy : implements\n"
    },
    {
      "id": "dev-state-nested-orientation",
      "name": "同期内部状態の方向を比較",
      "diagramType": "stateDiagram-v2",
      "purpose": "接続中に取得と適用を繰り返し、切断時には再接続待ちへ戻る。",
      "source": "stateDiagram-v2\n %% zugumi: orientation=auto\n direction LR\n state \"再接続を待機中\" as Waiting\n state \"文書の同期を実行中\" as Connected {\n  [*] --> Fetching\n  state \"更新された内容を取得\" as Fetching\n  state \"ローカルの内容へ適用\" as Applying\n  Fetching --> Applying : 差分の取得が完了\n  Applying --> Fetching : 次の差分を照会\n }\n Waiting --> Connected : 接続を確立\n Connected --> Waiting : 接続が切断\n"
    },
    {
      "id": "dev-er-comment-direction",
      "name": "長い属性説明と方向の比較",
      "diagramType": "erDiagram",
      "purpose": "注文と決済の識別子を区別し、説明コメントを含めて表示する。",
      "source": "erDiagram\n %% zugumi: orientation=auto\n direction RL\n PURCHASE ||--o{ PAYMENT_ATTEMPT : requests\n PURCHASE }o--|| CUSTOMER : belongs\n PURCHASE {\n  string purchaseIdentifier PK \"利用者に通知する注文の識別子\"\n  string paymentRequestIdentifier \"外部決済サービスへ渡す要求識別子\"\n }\n PAYMENT_ATTEMPT {\n  string paymentAttemptIdentifier PK \"決済を再照会するための受付番号\"\n }\n CUSTOMER {\n  string customerIdentifier PK \"購入を行った利用者の識別子\"\n }\n"
    },
    {
      "id": "dev-sequence-orientation-unsupported",
      "name": "シーケンスの方向変更を診断",
      "diagramType": "sequenceDiagram",
      "purpose": "参加者の左右の順序を持つ図に、未対応の向き比較を指定したときの診断を示す。",
      "source": "sequenceDiagram\n %% zugumi: orientation=auto\n participant U as 利用者\n participant A as 受付API\n U->>A: 保存を依頼\n A-->>U: 保存結果を返す\n"
    },
    {
      "id": "dev-c4-nested-boundaries",
      "name": "C4・二重の実行境界と証跡転送",
      "diagramType": "C4Deployment",
      "purpose": "実行環境と可用性ゾーンの境界をまたぐ証跡転送を確認する。",
      "source": "C4Deployment\n Deployment_Node(production, \"本番環境\", \"Production\") {\n  Deployment_Node(zone, \"第一ゾーン\", \"Availability Zone\") {\n   Container(collector, \"証跡収集\", \"Worker\", \"処理ごとの証跡をまとめる\")\n  }\n }\n Deployment_Node(storage, \"長期保管\", \"Archive\") {\n  ContainerDb(records, \"監査記録\", \"Object Storage\", \"保存期限と署名を管理する\")\n }\n Rel(collector, records, \"署名済み記録を保存期限つきで転送する\", \"HTTPS / Archive API\")\n"
    },
    {
      "id": "dev-c4-reverse-relations",
      "name": "C4・逆向きの通知と処理依頼",
      "diagramType": "C4Container",
      "purpose": "通知を受ける側から書いた関係と、処理依頼の上下方向を比較する。",
      "source": "C4Container\n Container(api, \"受付API\", \"HTTP API\", \"依頼の受付と状態の照会\")\n Container(queue, \"処理キュー\", \"Queue\", \"未処理の依頼を保持する\")\n Container(worker, \"計算処理\", \"Worker\", \"依頼を検証して結果を保存する\")\n Rel_Back(api, queue, \"受領した依頼の状態を受付へ通知する\", \"Webhook / Delivery receipt\")\n Rel_Up(worker, api, \"確定した処理結果を受付へ返す\", \"HTTPS / Result API\")\n Rel_Down(queue, worker, \"待機中の依頼を計算処理へ引き渡す\", \"AMQP / Work item\")\n"
    },
    {
      "id": "dev-c4-bidirectional-stream",
      "name": "C4・双方向の編集と権限確認",
      "diagramType": "C4Context",
      "purpose": "共同編集の操作と更新配信を一本の双方向関係として示す。",
      "source": "C4Context\n Person(editor, \"編集者\", \"共同で内容を編集する\")\n System(workspace, \"共同編集\", \"操作履歴を保持して変更を配信する\")\n System_Ext(permission, \"権限管理\", \"組織ごとの権限を管理する\")\n BiRel(editor, workspace, \"編集操作を送信し他の利用者の変更を受信する\", \"WebSocket / Edit event\")\n Rel(workspace, permission, \"公開範囲に応じた編集権限を問い合わせる\", \"HTTPS / Permission API\")\n"
    },
    {
      "id": "dev-c4-directional-monitoring",
      "name": "C4・監視境界をまたぐ設定と観測値",
      "diagramType": "C4Container",
      "purpose": "監視対象の設定変更と観測結果の集約を別々の関係にする。",
      "source": "C4Container\n Container_Boundary(target, \"監視対象\") {\n  Container(agent, \"収集代理\", \"Agent\", \"観測値を収集し設定を適用する\")\n }\n Container_Boundary(platform, \"監視基盤\") {\n  Container(config, \"設定管理\", \"Control API\", \"監視項目と間隔を管理する\")\n  ContainerDb(metrics, \"観測記録\", \"Time Series DB\", \"集計前の観測値を保持する\")\n }\n Rel_Down(config, agent, \"承認済みの監視設定を対象へ配信する\", \"HTTPS / Configuration\")\n Rel_Up(agent, metrics, \"障害の前後を照合できる観測値を保管する\", \"HTTPS / Batch ingest\")\n"
    },
    {
      "id": "dev-class-readable-accounting",
      "name": "会計記録のクラス名を単語で読む",
      "diagramType": "classDiagram",
      "purpose": "請求・訂正・会計仕訳を右から左へ読み、多重度と自然なクラス名の改行を確認する。",
      "source": "classDiagram\n direction RL\n class InvoiceRecord {\n  +String invoiceNumber\n  +Integer amountInYen\n }\n class AdjustmentRecord {\n  +String correctionReason\n  +Integer differenceInYen\n }\n class AccountingEntry {\n  +String accountingPeriod\n  +postToLedger() Boolean\n }\n InvoiceRecord \"1\" o-- \"0..*\" AdjustmentRecord : corrections\n AdjustmentRecord \"1\" --> \"1\" AccountingEntry : posts\n"
    },
    {
      "id": "dev-class-readable-http",
      "name": "HTTP・JSON識別子の境界",
      "diagramType": "classDiagram",
      "purpose": "HTTPやJSONの略語、camelCase、戻り値を含む三つのクラスをA5の列に配置する。",
      "source": "classDiagram\n direction LR\n class HTTPRequestPolicy {\n  +String requestIdentifier\n  +evaluateHTTPHeader(request) HTTPResult\n }\n class HTTPResponseCache {\n  +String responseIdentifier\n  +findJSONResponse(requestIdentifier) HTTPResult\n }\n class JSONAPIClient {\n  +String endpointIdentifier\n  +readHTTPResponse(requestIdentifier) HTTPResult\n }\n HTTPRequestPolicy --> HTTPResponseCache : queries\n HTTPResponseCache --> JSONAPIClient : fetches\n"
    },
    {
      "id": "dev-class-readable-snake",
      "name": "監査属性のsnake_case",
      "diagramType": "classDiagram",
      "purpose": "属性・メソッドのアンダースコアを保持し、単語の途中に不自然な改行を入れずに監査処理を読む。",
      "source": "classDiagram\n direction LR\n class AuditEventRecord {\n  +String correlation_identifier\n  +String event_source_name\n }\n class AuditEventStorage {\n  +String archive_directory\n  +append_event(event_identifier) AuditResult\n }\n class AuditEventQuery {\n  +String selected_period\n  +find_events(correlation_identifier) AuditResult\n }\n AuditEventRecord --> AuditEventStorage : append\n AuditEventStorage --> AuditEventQuery : reads\n"
    },
    {
      "id": "dev-class-readable-widths",
      "name": "長い単語へ列の余白を配分",
      "diagramType": "classDiagram",
      "purpose": "短いRuleとRequestの余白を使い、Authorizationのような長い語を持つクラス名を分割しない。",
      "source": "classDiagram\n direction RL\n class AuthorizationDecision {\n  +String authorizationScope\n  +Boolean allowed\n }\n class Rule {\n  +String reason\n  +apply(request) Decision\n }\n class Request {\n  +String subject\n  +String resource\n }\n Request --> Rule : evaluates\n Rule --> AuthorizationDecision : returns\n"
    },
    {
      "id": "dev-class-readable-mixed",
      "name": "和英混在の署名と抽象・静的メソッド",
      "diagramType": "classDiagram",
      "purpose": "日本語・英語の引数を持つ配送契約を、抽象メソッドの斜体、静的メソッドの下線、実装関係とともに読む。",
      "source": "classDiagram\n direction TB\n class HTTPDeliveryPolicy {\n  +String deliveryRegionIdentifier\n  +配達予定を取得する(customerIdentifier, 郵便番号) DeliveryDate*\n  +getAuthorizationDecision(requestIdentifier, 配送先) HTTPResult$\n }\n class HTTPDeliveryAdapter {\n  +String warehouseIdentifier\n  +配達予定を取得する(customerIdentifier, 郵便番号) DeliveryDate\n }\n HTTPDeliveryPolicy <|.. HTTPDeliveryAdapter : 実装する\n"
    },
    {
      "id": "dev-class-readable-unsplit-token",
      "name": "改行境界のない長い識別子",
      "diagramType": "classDiagram",
      "purpose": "分割境界を持たない旧形式の識別子は文字を省略せずに表示し、途中改行が残る制約を確認する。",
      "source": "classDiagram\n direction TB\n class TransactionReference {\n  +String identifierwithoutwordboundariesforlegacypaymentsystemtransactioncompatibility\n }\n class Record {\n  +String reference\n }\n TransactionReference --> Record : identifies\n"
    },
    {
      "id": "dev-er-readable-payment",
      "name": "決済表の説明を段落として読む",
      "diagramType": "erDiagram",
      "purpose": "決済の識別子・承認日時・承認額の説明を、文字を縮めず表内で読む。",
      "source": "erDiagram\n direction TB\n PAYMENT {\n  string paymentAttemptIdentifier PK \"決済を再照会するための受付番号\"\n  datetime authorizedAt \"決済事業者で承認が完了した日時\"\n  decimal authorizedAmount \"商品金額と配送料を合算して承認した金額\"\n }\n"
    },
    {
      "id": "dev-er-readable-accounting",
      "name": "会計の三表を向きと説明幅で調整",
      "diagramType": "erDiagram",
      "purpose": "横並びで記述した会計表を、向きの比較を許可して本文へ配置する。",
      "source": "erDiagram\n %% zugumi: orientation=auto\n direction LR\n ACCOUNT ||--o{ TRANSACTION : records\n TRANSACTION ||--o{ RECONCILIATION : reconciles\n ACCOUNT {\n  string accountIdentifier PK \"取引を集約するために使用する口座の識別子\"\n  string accountHolderName \"入金先を確認する際に表示する口座名義人の名前\"\n }\n TRANSACTION {\n  string transactionIdentifier PK \"外部へ通知するための取引の識別子\"\n  datetime submittedAt \"依頼元から取引を受け付けた日時\"\n }\n RECONCILIATION {\n  string reconciliationIdentifier PK \"照合記録を再取得するための識別子\"\n }\n"
    },
    {
      "id": "dev-er-readable-branch",
      "name": "分岐表の親だけ説明幅を広げる",
      "diagramType": "erDiagram",
      "purpose": "子の二表が幅を使う場合も、親の一表にある余白を説明へ配分する。",
      "source": "erDiagram\n %% zugumi: orientation=auto\n direction RL\n PURCHASE ||--o{ PAYMENT_ATTEMPT : requests\n PURCHASE }o--|| CUSTOMER : belongs\n PURCHASE {\n  string purchaseIdentifier PK \"利用者に通知する注文の識別子\"\n  string paymentRequestIdentifier \"外部決済サービスへ渡す要求識別子\"\n }\n PAYMENT_ATTEMPT {\n  string paymentAttemptIdentifier PK \"決済を再照会するための受付番号\"\n }\n CUSTOMER {\n  string customerIdentifier PK \"購入を行った利用者の識別子\"\n }\n"
    },
    {
      "id": "dev-er-readable-audit-table",
      "name": "八属性の監査表を縦横から調整",
      "diagramType": "erDiagram",
      "purpose": "An isolated table can use spare A5 width for complete comments. The bounded additional candidate reduces comment rows and height while keeping record order, identifiers, keys and the physical text floor; A4 retains the established layout.",
      "source": "erDiagram\n direction TB\n AUDIT {\n string attribute0 \"操作の前後で変更された内容を確認するための属性番号0の説明\"\n string attribute1 \"操作の前後で変更された内容を確認するための属性番号1の説明\"\n string attribute2 \"操作の前後で変更された内容を確認するための属性番号2の説明\"\n string attribute3 \"操作の前後で変更された内容を確認するための属性番号3の説明\"\n string attribute4 \"操作の前後で変更された内容を確認するための属性番号4の説明\"\n string attribute5 \"操作の前後で変更された内容を確認するための属性番号5の説明\"\n string attribute6 \"操作の前後で変更された内容を確認するための属性番号6の説明\"\n string attribute7 \"操作の前後で変更された内容を確認するための属性番号7の説明\"\n }\n"
    },
    {
      "id": "dev-er-readable-authored-breaks",
      "name": "作者の改行を保持して他の説明を調整",
      "diagramType": "erDiagram",
      "purpose": "明示した改行の位置を保ちながら、残りの属性説明に読みやすい幅を使う。",
      "source": "erDiagram\n direction TB\n PAYMENT {\n  string paymentAttemptIdentifier PK \"決済を再照会する<br/>ための受付番号\"\n  datetime authorizedAt \"決済事業者で承認が完了した日時\"\n  decimal authorizedAmount \"商品金額と配送料を合算して承認した金額\"\n }\n"
    },
    {
      "id": "dev-er-readable-cycle",
      "name": "循環する表は既存の配置を維持",
      "diagramType": "erDiagram",
      "purpose": "循環関係で段の幅を安全に見積もれない場合は、従来の候補を保持する。",
      "source": "erDiagram\n %% zugumi: orientation=auto\n direction TB\n ACCOUNT ||--o{ TRANSACTION : records\n TRANSACTION ||--o{ RECONCILIATION : reconciles\n ACCOUNT {\n  string accountIdentifier PK \"取引を集約するために使用する口座の識別子\"\n  string accountHolderName \"入金先を確認する際に表示する口座名義人の名前\"\n }\n TRANSACTION {\n  string transactionIdentifier PK \"外部へ通知するための取引の識別子\"\n  datetime submittedAt \"依頼元から取引を受け付けた日時\"\n }\n RECONCILIATION {\n  string reconciliationIdentifier PK \"照合記録を再取得するための識別子\"\n }\n RECONCILIATION ||--o{ ACCOUNT : returns\n"
    },
    {
      "id": "dev-c4-readable-auth",
      "name": "認証の接続名と外枠の余白",
      "diagramType": "C4Container",
      "purpose": "境界の手前にある接続説明と技術名を、外枠へ重ねずに表示する。",
      "source": "C4Container\n Person(user, \"文書を閲覧する担当者\", \"所属組織の文書だけを参照する\")\n System_Boundary(domain, \"組織別の文書管理\") {\n  Container(api, \"文書照会API\", \"Ruby / Rails\", \"利用者と対象文書を照合する\")\n  Container(auth, \"権限判定サービス\", \"Policy Engine\", \"組織と役割から許可を決める\")\n  ContainerDb(audit, \"操作監査台帳\", \"SQL\", \"実行者と対象と結果を保存する\")\n }\n Rel(user, api, \"認証済みの利用者として対象文書の内容を要求する\", \"HTTPS / JSON\")\n Rel(api, auth, \"要求された文書に対する閲覧権限を照会する\", \"HTTP / Policy API\")\n Rel(api, audit, \"照会の実行者と対象文書と判定結果を記録する\", \"SQL / Transaction\")\n"
    },
    {
      "id": "dev-c4-readable-monitoring",
      "name": "監視構成の境界見出しと技術名",
      "diagramType": "C4Container",
      "purpose": "異なる境界を結ぶ接続名を、境界線と見出しから離す。",
      "source": "C4Container\n Container_Boundary(target, \"監視対象\") {\n  Container(agent, \"収集代理\", \"Agent\", \"観測値を収集し設定を適用する\")\n }\n Container_Boundary(platform, \"監視基盤\") {\n  Container(config, \"設定管理\", \"Control API\", \"監視項目と間隔を管理する\")\n  ContainerDb(metrics, \"観測記録\", \"Time Series DB\", \"集計前の観測値を保持する\")\n }\n Rel_Down(config, agent, \"承認済みの監視設定を対象へ配信する\", \"HTTPS / Configuration\")\n Rel_Up(agent, metrics, \"障害の前後を照合できる観測値を保管する\", \"HTTPS / Batch ingest\")\n"
    },
    {
      "id": "dev-c4-readable-regions",
      "name": "二つの拠点から保管領域へ接続",
      "diagramType": "C4Deployment",
      "purpose": "二つの配備境界から共有保管領域へ向かう接続と説明の対応を追う。",
      "source": "C4Deployment\n Deployment_Node(east, \"東日本の拠点\", \"Region\") {\n  Container(eastlog, \"東日本の記録収集\", \"Agent\", \"障害調査用の記録をまとめる\")\n }\n Deployment_Node(west, \"西日本の拠点\", \"Region\") {\n  Container(westlog, \"西日本の記録収集\", \"Agent\", \"別拠点の記録をまとめる\")\n }\n Deployment_Node(store, \"共通の保管領域\", \"Cloud\") {\n  ContainerDb(archive, \"監査記録アーカイブ\", \"Object Storage\", \"保存期限まで変更を防止する\")\n }\n Rel(eastlog, archive, \"署名済みの記録を日時ごとの単位で保管する\", \"HTTPS / Object API\")\n Rel(westlog, archive, \"暗号化した記録を再送可能な単位で保管する\", \"HTTPS / Multipart\")\n"
    },
    {
      "id": "dev-c4-readable-nested",
      "name": "入れ子の実行環境から記録を転送",
      "diagramType": "C4Deployment",
      "purpose": "入れ子の境界線を横断する関係について、文字と境界の余白を確保する。",
      "source": "C4Deployment\n Deployment_Node(production, \"本番環境\", \"Production\") {\n  Deployment_Node(zone, \"第一ゾーン\", \"Availability Zone\") {\n   Container(collector, \"証跡収集\", \"Worker\", \"処理ごとの証跡をまとめる\")\n  }\n }\n Deployment_Node(storage, \"長期保管\", \"Archive\") {\n  ContainerDb(records, \"監査記録\", \"Object Storage\", \"保存期限と署名を管理する\")\n }\n Rel(collector, records, \"署名済み記録を保存期限つきで転送する\", \"HTTPS / Archive API\")\n"
    },
    {
      "id": "dev-c4-readable-order-caption",
      "name": "長い境界名を持つ注文処理",
      "diagramType": "C4Container",
      "purpose": "長い境界見出しと購入操作の説明を、同じ紙面で分離して読む。",
      "source": "C4Container\nPerson(customer, \"購入を希望するお客様\", \"購入したい商品と配送先を入力する利用者\")\nSystem_Boundary(shop, \"商品販売と注文管理を担当する電子商取引システム\") {\n Container(web, \"購入手続き画面\", \"Vue / TypeScript\", \"カートの内容と配送先と支払い方法を確認して注文を確定する\")\n Container(api, \"注文受付API\", \"Ruby / Rails\", \"注文情報を検証して在庫を引き当て支払いの承認を処理する\")\n ContainerDb(db, \"注文保存データベース\", \"MySQL\", \"確定した注文と明細と状態変更履歴を永続化する\")\n}\nRel(customer, web, \"購入する商品を選択して配送先を登録する\")\nRel(web, api, \"注文を確定するための申請を送信する\", \"HTTPS\")\nRel(api, db, \"注文と配送予定をトランザクション内で保存する\", \"SQL\")\n"
    },
    {
      "id": "dev-c4-readable-components",
      "name": "申請の権限判定と履歴保存",
      "diagramType": "C4Component",
      "purpose": "三つの処理責務を同じ境界に置き、長い接続説明と技術名を読む。",
      "source": "C4Component\n Container_Boundary(api, \"申請内容の確認\") {\n  Component(entry, \"申請受付\", \"Controller\", \"変更内容を受け取る\")\n  Component(policy, \"権限の判定\", \"Policy\", \"対象組織の操作権限を調べる\")\n  Component(save, \"変更の記録\", \"Repository\", \"判定後に履歴を保存する\")\n }\n Rel(entry, policy, \"対象と操作を伝えて変更の許可を確認する\", \"Ruby / Policy call\")\n Rel(policy, save, \"許可された変更と判定の根拠を保存する\", \"SQL / Transaction\")\n"
    },
    {
      "id": "dev-sequence-readable-eight-handoff",
      "name": "8担当の引き継ぎ",
      "diagramType": "sequenceDiagram",
      "purpose": "8人の参加者と時系列のメッセージをA5に組む。",
      "source": "sequenceDiagram\n participant A as 開発\n participant B as 試験\n participant C as 保安\n participant D as 運用\n participant E as 広報\n participant F as 支援\n participant G as 承認\n participant H as 配布\n A->>B: 検証を依頼\n B->>C: 確認結果を提出\n C->>D: 対策を連絡\n D->>E: 作業時間を通知\n E->>F: 案内内容を共有\n F->>G: 問合せ対応を確認\n G->>H: 配布を承認\n H-->>A: 実施結果を報告\n"
    },
    {
      "id": "dev-sequence-readable-ten-notification",
      "name": "10担当の受付と通知",
      "diagramType": "sequenceDiagram",
      "purpose": "短い参加者名と離れた相手への通知を組む。",
      "source": "sequenceDiagram\nparticipant P0 as 受付\nparticipant P1 as 認証\nparticipant P2 as 注文\nparticipant P3 as 在庫\nparticipant P4 as 決済\nparticipant P5 as 配送\nparticipant P6 as 通知\nparticipant P7 as 監査\nparticipant P8 as 運用\nparticipant P9 as 利用\nP0->>P1: 照合\nP1->>P2: 受付\nP2->>P3: 引当\nP3-->>P2: 結果\nP2->>P9: 注文番号を通知\n"
    },
    {
      "id": "dev-sequence-readable-eight-fragments",
      "name": "8担当の分岐・並行処理",
      "diagramType": "sequenceDiagram",
      "purpose": "分岐、並行処理、活性区間の意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 担当1\nparticipant P1 as 担当2\nparticipant P2 as 担当3\nparticipant P3 as 担当4\nparticipant P4 as 担当5\nparticipant P5 as 担当6\nparticipant P6 as 担当7\nparticipant P7 as 担当8\nP0->>P1: 検証を依頼\nactivate P1\nalt 更新が可能\nP1->>P2: 台帳へ保存\nP2-->>P1: 保存結果\nelse 差し戻し\nP1-->>P0: 理由を返す\nend\npar 記録\nP1->>P6: 監査記録\nand 通知\nP1->>P7: 結果を通知\nend\ndeactivate P1\n"
    },
    {
      "id": "dev-sequence-readable-authored-breaks",
      "name": "作者指定の改行",
      "diagramType": "sequenceDiagram",
      "purpose": "6参加者の名前に含む複数のbr表記を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 開発<br>受付\nparticipant P1 as 試験<br />確認\nparticipant P2 as 保安<BR/>監査\nparticipant P3 as 運用<br/>調整\nparticipant P4 as 広報<br>配信\nparticipant P5 as 配布<br/>承認\nP0->>P1: 内容を検証\nP1->>P2: 結果を通知\nP2->>P5: 調整の完了を報告\n"
    },
    {
      "id": "dev-sequence-readable-human-actors",
      "name": "人物とサービスの連携",
      "diagramType": "sequenceDiagram",
      "purpose": "人物アイコンとサービスの順序、応答の破線を保持する。",
      "source": "sequenceDiagram\nactor A as 利用者\nparticipant B as 受付\nparticipant C as 保存\nactor D as 担当者\nA->>B: 依頼する\nB->>C: 登録\nC-->>B: 完了\nB->>D: 調査を依頼\nD-->>A: 結果を報告\n"
    },
    {
      "id": "dev-sequence-readable-twelve-limit",
      "name": "12担当の幅の制約",
      "diagramType": "sequenceDiagram",
      "purpose": "12参加者で読める文字を保ち、収まらない用紙は診断する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nparticipant P10 as 分析基盤\nparticipant P11 as 顧客窓口\nP0->>P1: 内容を確認する\nP1->>P11: 調査結果と判断内容を全体へ通知\n"
    },
    {
      "id": "dev-xy-api-latency",
      "name": "API応答時間のPR比較",
      "diagramType": "xychart-beta",
      "purpose": "API変更前後の測定値と軸の順序を保つ。",
      "source": "xychart-beta\n title \"Latency\"\n x-axis [Read, Write, Search, Export]\n y-axis \"ms\" 0 --> 100\n bar \"Before\" [40, 65, 80, 90]\n line \"After\" [25, 45, 60, 65]\n"
    },
    {
      "id": "dev-xy-queue-capacity",
      "name": "キューの負荷推移",
      "diagramType": "xychart-beta",
      "purpose": "時系列の点と量の意味を維持したA4/A5比較。",
      "source": "xychart-beta\n title \"Queue\"\n x-axis [T1, T2, T3, T4, T5]\n y-axis \"Jobs\" 0 --> 100\n line \"Received\" [20, 40, 70, 60, 40]\n line \"Completed\" [15, 35, 65, 65, 45]\n"
    },
    {
      "id": "dev-sankey-api-traffic",
      "name": "APIの処理量配分",
      "diagramType": "sankey-beta",
      "purpose": "合流と分岐の処理件数を維持。",
      "source": "sankey-beta\nGateway,Cache,70\nGateway,Database,30\nCache,Response,70\nDatabase,Response,30\n"
    },
    {
      "id": "dev-sankey-pr-tests",
      "name": "PR検証の結果配分",
      "diagramType": "sankey-beta",
      "purpose": "検証対象から結果までの重み付き関係。",
      "source": "sankey-beta\nUnit,Pass,70\nUnit,Retry,10\nIntegration,Pass,30\nIntegration,Retry,10\nRetry,Fixed,15\nRetry,Open,5\n"
    },
    {
      "id": "dev-packet-request-header",
      "name": "リクエストのバイナリヘッダー",
      "diagramType": "packet-beta",
      "purpose": "フィールドのビット範囲と表示番号を維持。",
      "source": "packet-beta\n0-7: \"Version\"\n8-15: \"Flags\"\n16-31: \"Length\"\n32-63: \"Request ID\"\n"
    },
    {
      "id": "dev-packet-event-frame",
      "name": "イベント配送フレーム",
      "diagramType": "packet-beta",
      "purpose": "複数行のフィールドと予約領域を維持。",
      "source": "packet-beta\n0-15: \"Event type\"\n16-31: \"Schema\"\n32-63: \"Sequence\"\n64-95: \"Payload bytes\"\n"
    },
    {
      "id": "dev-kanban-api-migration",
      "name": "API移行の作業ボード",
      "diagramType": "kanban",
      "purpose": "カードの列への所属と原稿内順序を維持。",
      "source": "kanban\n todo[準備]\n  contract[契約テスト]\n  guide[移行手順]\n doing[実装]\n  api[API移行]\n  rollback[復旧手順]\n done[完了]\n  monitor[監視]\n"
    },
    {
      "id": "dev-kanban-pr-review",
      "name": "PRレビューの確認ボード",
      "diagramType": "kanban",
      "purpose": "レビュー項目と担当付きカードの順序を維持。",
      "source": "kanban\n todo[確認待ち]\n  compat[互換性]\n review[確認中]\n  perf[性能]\n  security[認可]\n done[承認]\n  unit[単体テスト]\n"
    },
    {
      "id": "dev-radar-design-quality",
      "name": "設計変更の観点比較",
      "diagramType": "radar-beta",
      "purpose": "軸と二つの系列値を維持。",
      "source": "radar-beta\n title 設計変更\n axis p[\"性能\"], s[\"安全性\"], m[\"保守性\"], c[\"互換性\"]\n curve before[\"変更前\"]{3,4,2,5}\n curve after[\"変更後\"]{4,4,4,5}\n max 5\n min 0\n"
    },
    {
      "id": "dev-radar-release-readiness",
      "name": "リリース準備の評価",
      "diagramType": "radar-beta",
      "purpose": "五つの評価軸と上限を維持。",
      "source": "radar-beta\n title リリース準備\n axis t[\"試験\"], o[\"監視\"], r[\"復旧\"], d[\"文書\"], m[\"移行\"]\n curve target[\"目標\"]{5,5,5,5,5}\n curve current[\"現状\"]{5,4,4,3,4}\n max 5\n min 0\n"
    },
    {
      "id": "dev-treemap-bundle-size",
      "name": "配布コードの構成",
      "diagramType": "treemap-beta",
      "purpose": "階層とバイト数の葉を維持。",
      "source": "treemap-beta\n\"Client\"\n  \"UI\": 60\n  \"State\": 40\n\"Server\"\n  \"API\": 50\n  \"Jobs\": 30\n"
    },
    {
      "id": "dev-treemap-test-scope",
      "name": "PRテスト範囲の構成",
      "diagramType": "treemap-beta",
      "purpose": "階層と検証件数の対応を維持。",
      "source": "treemap-beta\n\"Unit\"\n  \"Domain\": 45\n  \"Parser\": 30\n\"Integration\"\n  \"API\": 35\n  \"Queue\": 25\n"
    },
    {
      "id": "dev-xy-japanese-pr-delta",
      "name": "PR前後の応答時間差分",
      "diagramType": "xychart-beta",
      "purpose": "負の棒を含む性能差分。ゼロ基線と正負双方の値を保つ。",
      "source": "xychart-beta\n title \"応答時間の差分\"\n x-axis [\"注文\", \"検索\", \"集計\", \"通知\"]\n y-axis \"ミリ秒\" -30 --> 30\n bar \"差分\" [-15, 10, -20, 5]\n line \"基準\" [0, 0, 0, 0]\n"
    },
    {
      "id": "dev-sankey-japanese-orders",
      "name": "注文処理の確定結果",
      "diagramType": "sankey-beta",
      "purpose": "日本語の処理名と分岐・合流の件数を保持。",
      "source": "sankey-beta\n\"注文受付\",\"在庫引当\",90\n\"注文受付\",\"在庫なし\",10\n\"在庫引当\",\"決済成功\",80\n\"在庫引当\",\"決済失敗\",10\n\"決済成功\",\"注文確定\",80\n"
    },
    {
      "id": "dev-packet-japanese-events",
      "name": "日本語の監査イベント形式",
      "diagramType": "packet-beta",
      "purpose": "日本語のフィールド名と32ビット単位の範囲を維持。",
      "source": "packet-beta\n0-7: \"形式版\"\n8-15: \"種別\"\n16-31: \"本文長\"\n32-63: \"処理番号\"\n64-95: \"発生時刻\"\n"
    },
    {
      "id": "dev-kanban-japanese-release",
      "name": "本番移行の確認ボード",
      "diagramType": "kanban",
      "purpose": "少し長い日本語の確認名をカード内で折り返し、順序と列を維持。",
      "source": "kanban\n todo[未着手]\n  procedure[移行手順の確認]\n  access[利用権限の確認]\n review[確認中]\n  recovery[復旧手順の実行]\n  load[負荷試験の実施]\n done[完了]\n  monitor[監視項目の追加]\n"
    },
    {
      "id": "dev-radar-japanese-observability",
      "name": "運用設計の観測性評価",
      "diagramType": "radar-beta",
      "purpose": "日本語の観点名・二系列と評価上限を維持。",
      "source": "radar-beta\n title 運用設計の評価\n axis detect[\"検知速度\"], debug[\"調査容易性\"], recover[\"復旧速度\"], toil[\"運用負荷\"]\n curve before[\"変更前\"]{3,2,3,2}\n curve after[\"変更後\"]{4,4,4,3}\n max 5\n min 0\n"
    },
    {
      "id": "dev-treemap-japanese-maintenance",
      "name": "保守対象の構成比",
      "diagramType": "treemap-beta",
      "purpose": "日本語の階層・葉名と保守件数の対応を保持。",
      "source": "treemap-beta\n\"業務処理\"\n  \"注文管理\": 60\n  \"在庫管理\": 40\n\"共通基盤\"\n  \"認証認可\": 50\n  \"監視通知\": 30\n"
    },
    {
      "id": "dev-route-split-tb",
      "name": "保存後の二経路を上から下へ読む",
      "diagramType": "flowchart",
      "purpose": "広い保存箱から短い受付結果と通知処理へ分かれ、接続可能な軸をそのまま使う。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  save[\"受信内容と処理予定を保存\"]\n  accepted[\"受付済み\"]\n  worker[\"通知処理\"]\n  sent[\"送信済み\"]\n  begin --> save\n  save --> accepted\n  save -.->|通知予定| worker\n  worker --> sent\n"
    },
    {
      "id": "dev-route-split-bt",
      "name": "保存後の二経路を下から上へ読む",
      "diagramType": "flowchart",
      "purpose": "広い保存箱から短い受付結果と通知処理へ分かれ、接続可能な軸をそのまま使う。",
      "source": "flowchart BT\n  begin[\"受付\"]\n  save[\"受信内容と処理予定を保存\"]\n  accepted[\"受付済み\"]\n  worker[\"通知処理\"]\n  sent[\"送信済み\"]\n  begin --> save\n  save --> accepted\n  save -.->|通知予定| worker\n  worker --> sent\n"
    },
    {
      "id": "dev-route-split-lr",
      "name": "保存後の二経路を左から右へ読む",
      "diagramType": "flowchart",
      "purpose": "行高のある保存箱から二つに分かれる横向き経路で、安全な共通区間に線をそろえる。",
      "source": "flowchart LR\n  begin[\"受付\"]\n  save[\"受信内容と<br/>処理予定を<br/>保存\"]\n  accepted[\"受付済み\"]\n  worker[\"通知処理\"]\n  sent[\"送信済み\"]\n  begin --> save\n  save --> accepted\n  save -.->|通知予定| worker\n  worker --> sent\n"
    },
    {
      "id": "dev-route-split-rl",
      "name": "保存後の二経路を右から左へ読む",
      "diagramType": "flowchart",
      "purpose": "行高のある保存箱から二つに分かれる横向き経路で、安全な共通区間に線をそろえる。",
      "source": "flowchart RL\n  begin[\"受付\"]\n  save[\"受信内容と<br/>処理予定を<br/>保存\"]\n  accepted[\"受付済み\"]\n  worker[\"通知処理\"]\n  sent[\"送信済み\"]\n  begin --> save\n  save --> accepted\n  save -.->|通知予定| worker\n  worker --> sent\n"
    },
    {
      "id": "dev-route-return-tb",
      "name": "再調査の箱の下から照合へ戻る",
      "diagramType": "flowchart",
      "purpose": "戻り元の箱から読み進む側へ線を出し、外周を通って最初の照合へ戻る。",
      "source": "flowchart TB\n  begin[\"申請を照合\"]\n  decision{\"条件を確認\"}\n  retry[\"再調査する\"]\n  approve[\"承認する\"]\n  finish[\"記録する\"]\n  begin --> decision\n  decision -->|適合| approve\n  decision -->|再調査| retry\n  approve --> finish\n  retry --> begin\n"
    },
    {
      "id": "dev-route-return-bt",
      "name": "再調査の箱の上から照合へ戻る",
      "diagramType": "flowchart",
      "purpose": "戻り元の箱から読み進む側へ線を出し、外周を通って最初の照合へ戻る。",
      "source": "flowchart BT\n  begin[\"申請を照合\"]\n  decision{\"条件を確認\"}\n  retry[\"再調査する\"]\n  approve[\"承認する\"]\n  finish[\"記録する\"]\n  begin --> decision\n  decision -->|適合| approve\n  decision -->|再調査| retry\n  approve --> finish\n  retry --> begin\n"
    },
    {
      "id": "dev-route-return-lr",
      "name": "再調査の箱の右から照合へ戻る",
      "diagramType": "flowchart",
      "purpose": "戻り元の箱から読み進む側へ線を出し、外周を通って最初の照合へ戻る。",
      "source": "flowchart LR\n  begin[\"申請を照合\"]\n  decision{\"条件を確認\"}\n  retry[\"再調査する\"]\n  approve[\"承認する\"]\n  finish[\"記録する\"]\n  begin --> decision\n  decision -->|適合| approve\n  decision -->|再調査| retry\n  approve --> finish\n  retry --> begin\n"
    },
    {
      "id": "dev-route-return-rl",
      "name": "再調査の箱の左から照合へ戻る",
      "diagramType": "flowchart",
      "purpose": "戻り元の箱から読み進む側へ線を出し、外周を通って最初の照合へ戻る。",
      "source": "flowchart RL\n  begin[\"申請を照合\"]\n  decision{\"条件を確認\"}\n  retry[\"再調査する\"]\n  approve[\"承認する\"]\n  finish[\"記録する\"]\n  begin --> decision\n  decision -->|適合| approve\n  decision -->|再調査| retry\n  approve --> finish\n  retry --> begin\n"
    },
    {
      "id": "dev-route-merge-tb",
      "name": "二経路を広い保存箱へ合流・縦順",
      "diagramType": "flowchart",
      "purpose": "二つの検証結果を同じ箱へ入れ、ラベルと接続点を保ちながら合流前の細かな折れを抑える。",
      "source": "flowchart TB\n  api[\"API受付\"]\n  batch[\"一括受付\"]\n  online[\"即時検証\"]\n  offline[\"予約検証\"]\n  save[\"検証した二つの結果を保存\"]\n  api --> online\n  batch --> offline\n  online -->|即時結果| save\n  offline -.->|予約結果| save\n"
    },
    {
      "id": "dev-route-merge-bt",
      "name": "二経路を広い保存箱へ合流・上向き",
      "diagramType": "flowchart",
      "purpose": "二つの検証結果を同じ箱へ入れ、ラベルと接続点を保ちながら合流前の細かな折れを抑える。",
      "source": "flowchart BT\n  api[\"API受付\"]\n  batch[\"一括受付\"]\n  online[\"即時検証\"]\n  offline[\"予約検証\"]\n  save[\"検証した二つの結果を保存\"]\n  api --> online\n  batch --> offline\n  online -->|即時結果| save\n  offline -.->|予約結果| save\n"
    },
    {
      "id": "dev-route-merge-lr",
      "name": "二経路を広い保存箱へ合流・横順",
      "diagramType": "flowchart",
      "purpose": "行高のある保存箱に二つの横向き経路が合流するとき、矢頭を保って直線で結ぶ。",
      "source": "flowchart LR\n  api[\"API受付\"]\n  batch[\"一括受付\"]\n  online[\"即時検証\"]\n  offline[\"予約検証\"]\n  save[\"検証した<br/>二つの結果を<br/>保存\"]\n  api --> online\n  batch --> offline\n  online -->|即時結果| save\n  offline -.->|予約結果| save\n"
    },
    {
      "id": "dev-route-merge-rl",
      "name": "二経路を広い保存箱へ合流・逆横順",
      "diagramType": "flowchart",
      "purpose": "行高のある保存箱に二つの横向き経路が合流するとき、矢頭を保って直線で結ぶ。",
      "source": "flowchart RL\n  api[\"API受付\"]\n  batch[\"一括受付\"]\n  online[\"即時検証\"]\n  offline[\"予約検証\"]\n  save[\"検証した<br/>二つの結果を<br/>保存\"]\n  api --> online\n  batch --> offline\n  online -->|即時結果| save\n  offline -.->|予約結果| save\n"
    },
    {
      "id": "dev-route-diamond-tb",
      "name": "菱形の斜面から左右の結果へ",
      "diagramType": "flowchart",
      "purpose": "斜めの境界上に矢頭を置き、分岐の文字と行き先の対応を保つ。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  check{\"審査内容を照合\"}\n  ok(\"承認\")\n  ng(\"保留\")\n  done[\"記録\"]\n  begin --> check\n  check -->|承認| ok\n  check -->|保留| ng\n  ok --> done\n  ng --> done\n"
    },
    {
      "id": "dev-route-rounded-bt",
      "name": "角丸の処理を上向きにつなぐ",
      "diagramType": "flowchart",
      "purpose": "角丸の輪郭に沿った接続と、上向きの戻りを確認する。",
      "source": "flowchart BT\n  begin([\"受付開始\"])\n  check(\"確認する\")\n  retry(\"再試行\")\n  done([\"受付完了\"])\n  begin --> check\n  check -->|保留| retry\n  check -->|完了| done\n  retry --> begin\n"
    },
    {
      "id": "dev-route-cylinder-lr",
      "name": "保存領域と検証を横につなぐ",
      "diagramType": "flowchart",
      "purpose": "円筒形の曲面と側面に接する線、破線の戻り先を保つ。",
      "source": "flowchart LR\n  begin[\"入力\"]\n  store[(\"原本を保存\")]\n  verify[\"検証\"]\n  done(\"確定\")\n  begin --> store\n  store --> verify\n  verify --> done\n  done -.->|再検証| store\n"
    },
    {
      "id": "dev-route-circle-rl",
      "name": "円形の受付から右から左へ分岐",
      "diagramType": "flowchart",
      "purpose": "円形の塗りを長方形として扱わず、線と矢頭が実際の輪郭に接することを確かめる。",
      "source": "flowchart RL\n  begin((\"受付\"))\n  check(\"内容照合\")\n  send((\"送信\"))\n  wait((\"待機\"))\n  done([\"完了\"])\n  begin --> check\n  check -->|可能| send\n  check -->|保留| wait\n  send --> done\n  wait -->|再試行| check\n"
    },
    {
      "id": "dev-route-nested-return",
      "name": "処理枠をまたいで受付へ戻る",
      "diagramType": "flowchart",
      "purpose": "異なる枠をまたぐ戻りを、見出しや他の箱へ重ねずに追う。",
      "source": "flowchart TB\n  subgraph input[\"受付窓口\"]\n    begin[\"申請受付\"]\n    verify[\"入力検証\"]\n  end\n  subgraph reviewer[\"審査窓口\"]\n    review[\"担当確認\"]\n    retry[\"差し戻し\"]\n    done[\"記録確定\"]\n  end\n  begin --> verify\n  verify --> review\n  review -->|要確認| retry\n  review -->|承認| done\n  retry -.->|再受付| begin\n"
    },
    {
      "id": "dev-route-local-directions",
      "name": "局所方向が異なる二つの処理枠",
      "diagramType": "flowchart",
      "purpose": "外側の方向と局所の方向を区別し、独立した枠内の戻り線を確認する。",
      "source": "flowchart LR\n  subgraph outer[\"処理全体\"]\n    subgraph collect[\"収集処理\"]\n      direction TB\n      a[\"収集\"]\n      b[\"点検\"]\n      c[\"再取得\"]\n    end\n    subgraph publish[\"登録処理\"]\n      direction RL\n      x[\"登録\"]\n      y[\"照合\"]\n      z[\"記録\"]\n    end\n  end\n  a --> b\n  b --> c\n  c -->|取り直し| a\n  x --> y\n  y --> z\n"
    },
    {
      "id": "dev-route-parallel-ports",
      "name": "同じ二箱を結ぶ三種類の関係",
      "diagramType": "flowchart",
      "purpose": "同じ始終点でも異なる意味を持つ線を束ねず、それぞれのラベルと矢頭を残す。",
      "source": "flowchart TB\n  begin[\"送信側\"]\n  middle[\"受信側\"]\n  done[\"監査記録\"]\n  begin -->|要求| middle\n  begin -.->|通知| middle\n  begin <-->|確認| middle\n  middle --> done\n"
    },
    {
      "id": "dev-route-self-loops",
      "name": "自己再試行と前工程への戻り",
      "diagramType": "flowchart",
      "purpose": "自己ループを別工程への戻りと区別し、同じ箱の二つの接続点と条件を維持する。",
      "source": "flowchart LR\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n  done -->|やり直し| begin\n"
    },
    {
      "id": "dev-route-heavy-tb",
      "name": "太い輪郭と両端の記号を保つ",
      "diagramType": "flowchart",
      "purpose": "太い箱の罫と丸端・交差端が接触せず、意味の異なる線端を保持する。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  save[\"原本と確認結果を保存\"]\n  left(\"照合\")\n  right[\"記録\"]\n  begin x--x|確認| save\n  save o--o|原本| left\n  save ==>|結果| right\n  style save stroke:#6d3530,stroke-width:8px\n  style left stroke:#6d3530,stroke-width:5px\n"
    },
    {
      "id": "dev-route-heavy-rl",
      "name": "太い外枠の左側に余白がない戻り線",
      "diagramType": "flowchart",
      "purpose": "再検査の外枠は8pxで、読み方向である左の描画余白は3pxしかない。左から出すと既存の端部余白を確保できないため、紙外に出ずに下から回る既存経路を維持する。",
      "source": "flowchart RL\n  begin[\"検査受付\"]\n  check[\"検査内容を確認\"]\n  retry[\"再検査\"]\n  done[\"完了\"]\n  begin --> check\n  check -->|要確認| retry\n  check -->|合格| done\n  retry ==>|再投入| begin\n  style retry stroke:#6d3530,stroke-width:8px\n  style begin stroke:#6d3530,stroke-width:5px\n"
    },
    {
      "id": "dev-route-fold-tb",
      "name": "二列へ折り返す連続工程",
      "diagramType": "flowchart",
      "purpose": "段をまたぐ接続の読み順と各段内の直線を保ち、先頭へ戻る折り返しを確認する。",
      "source": "flowchart TB\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受入\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3{\"04 担当照会\"}\n  n4[\"05 保存準備\"]\n  n5[\"06 保存\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-route-fold-lr",
      "name": "二行へ折り返す連続工程",
      "diagramType": "flowchart",
      "purpose": "段をまたぐ接続の読み順と各段内の直線を保ち、先頭へ戻る折り返しを確認する。",
      "source": "flowchart LR\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受入\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3{\"04 担当照会\"}\n  n4[\"05 保存準備\"]\n  n5[\"06 保存\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-wrap-numbered-lr",
      "name": "横書きの番号付き受領工程",
      "diagramType": "flowchart",
      "purpose": "番号、二字の日本語単語、折り返した工程順を保ち、狭い箱の中の改行を比較する。",
      "source": "flowchart LR\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受領\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3[\"04 担当照会\"]\n  n4[\"05 請求準備\"]\n  n5[\"06 請求\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-wrap-numbered-rl",
      "name": "右から読む番号付き受領工程",
      "diagramType": "flowchart",
      "purpose": "番号、二字の日本語単語、折り返した工程順を保ち、狭い箱の中の改行を比較する。",
      "source": "flowchart RL\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受領\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3[\"04 担当照会\"]\n  n4[\"05 請求準備\"]\n  n5[\"06 請求\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-wrap-numbered-tb",
      "name": "縦の二列で受領工程を読む",
      "diagramType": "flowchart",
      "purpose": "番号、二字の日本語単語、折り返した工程順を保ち、狭い箱の中の改行を比較する。",
      "source": "flowchart TB\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受領\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3[\"04 担当照会\"]\n  n4[\"05 請求準備\"]\n  n5[\"06 請求\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-wrap-numbered-bt",
      "name": "下から上の二列で受領工程を読む",
      "diagramType": "flowchart",
      "purpose": "番号、二字の日本語単語、折り返した工程順を保ち、狭い箱の中の改行を比較する。",
      "source": "flowchart BT\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 受領\"]\n  n1[\"02 原本確認\"]\n  n2[\"03 入力検証\"]\n  n3[\"04 担当照会\"]\n  n4[\"05 請求準備\"]\n  n5[\"06 請求\"]\n  n6[\"07 結果照合\"]\n  n7[\"08 通知準備\"]\n  n8[\"09 通知\"]\n  n9[\"10 受領確認\"]\n  n10[\"11 監査記録\"]\n  n11[\"12 完了\"]\n  n0 --> n1\n  n1 --> n2\n  n2 --> n3\n  n3 --> n4\n  n4 --> n5\n  n5 --> n6\n  n6 --> n7\n  n7 --> n8\n  n8 --> n9\n  n9 --> n10\n  n10 --> n11\n"
    },
    {
      "id": "dev-wrap-mixed-api",
      "name": "日本語とAPI識別子を混在させる",
      "diagramType": "flowchart",
      "purpose": "和文と欧文識別子を同じ工程名で扱い、単語内の文字を変えずに折り返す。",
      "source": "flowchart LR\n  %% zugumi: lanes=2 style=return fit=auto\n  n0[\"01 注文APIで受付\"]\n  n1[\"02 入力JSONを検証\"]\n  n2[\"03 OrderServiceで照会\"]\n  n3[\"04 注文記録を保存\"]\n  n4[\"05 HTTP応答を作成\"]\n  n5[\"06 通知APIを呼出\"]\n  n6[\"07 結果JSONを照合\"]\n  n7[\"08 監査記録を保存\"]\n  n0 --> n1 --> n2 --> n3 --> n4 --> n5 --> n6 --> n7\n"
    },
    {
      "id": "dev-wrap-explicit-lines",
      "name": "作者が指定した改行と空行を保つ",
      "diagramType": "flowchart",
      "purpose": "作者が単語の途中に指定した改行や空行は、自動組版でも結合しない。",
      "source": "flowchart TB\n  %% zugumi: fit=auto\n  n0[\"01 原<br/>本確認\"]\n  n1[\"02 入力<br/><br/>検証\"]\n  n2[\"03 Order<br/>Service\"]\n  n3[\"04 受領確認\"]\n  n0 --> n1 --> n2 --> n3\n"
    },
    {
      "id": "dev-wrap-framed-headings",
      "name": "受付枠の見出しと工程名を分けて読む",
      "diagramType": "flowchart",
      "purpose": "枠の見出し、各工程、枠をまたぐ接続を保ちながら和文を配置する。",
      "source": "flowchart TB\n  %% zugumi: fit=auto\n  subgraph intake[\"受領記録と担当者への通知内容を確認する受付処理\"]\n    direction LR\n    n0[\"01 原本確認\"] --> n1[\"02 入力検証\"] --> n2[\"03 受領確認\"]\n  end\n  subgraph notice[\"配信結果と監査記録を照合する通知処理\"]\n    direction LR\n    n3[\"04 通知準備\"] --> n4[\"05 結果照合\"] --> n5[\"06 監査記録\"]\n  end\n  n2 --> n3\n"
    },
    {
      "id": "dev-wrap-condition-captions",
      "name": "長い日本語の条件を矢印に添える",
      "diagramType": "flowchart",
      "purpose": "分岐条件と戻り線の長い日本語を、ラベルと線の対応を保って読む。",
      "source": "flowchart LR\n  %% zugumi: fit=auto\n  request[\"注文記録を照合\"] --> check{\"受領内容を確認\"}\n  check -->|担当者の承認記録を照合できる場合| accept[\"請求準備へ進む\"]\n  check -->|追加の原本確認と再調査が必要な場合| inspect[\"調査結果を記録\"]\n  inspect -. 受領内容と更新履歴を再確認する .-> request\n"
    },
    {
      "id": "dev-loop-two-tb",
      "name": "上下へ進む確認を左右の面で再試行",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-two-bt",
      "name": "上向きの確認を左右の面で再試行",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart BT\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-two-lr",
      "name": "横へ進む確認を上下の面で再試行",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart LR\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-two-rl",
      "name": "右から読む確認を上下の面で再試行",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart RL\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-outer-return-lr",
      "name": "自己再試行と外周の差し戻しを分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart LR\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n  done -->|やり直し| begin\n"
    },
    {
      "id": "dev-loop-local-bt",
      "name": "外側と異なる向きの枠で再試行を分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart LR\n  subgraph frame[\"再確認窓口\"]\n    direction BT\n    begin[\"受付\"]\n    review[\"確認\"]\n    done[\"完了\"]\n    begin --> review\n    review -->|再読| review\n    review -.->|再照会| review\n    review --> done\n  end\n"
    },
    {
      "id": "dev-loop-heavy-rl",
      "name": "太い輪郭の上下に再試行を分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart RL\n  begin[\"受付\"]\n  review[\"確認\"]\n  done[\"完了\"]\n  begin --> review\n  review ==>|再読| review\n  review -.->|再照会| review\n  review --> done\n  style review stroke-width:4px\n"
    },
    {
      "id": "dev-loop-three-diamond",
      "name": "三つの再確認と丸端を菱形の両側に保つ",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  review{\"照合\"}\n  done[\"完了\"]\n  begin --> review\n  review o--o|再読| review\n  review -.->|再照会| review\n  review -->|追記| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-stadium-tb",
      "name": "丸い端の工程で再試行を左右に分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  review([\"照合\"])\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-circle-lr",
      "name": "丸い工程の上下で条件を分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart LR\n  begin[\"受付\"]\n  review((\"照合\"))\n  done[\"完了\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n"
    },
    {
      "id": "dev-loop-nested-bt",
      "name": "二重の枠の内側で再試行を分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart LR\n  subgraph outer[\"運用\"]\n    direction TB\n    subgraph inner[\"再確認窓口\"]\n      direction BT\n      begin[\"受付\"]\n      review[\"照合\"]\n      done[\"完了\"]\n      begin --> review\n      review -->|再読| review\n      review -.->|再照会| review\n      review --> done\n    end\n  end\n"
    },
    {
      "id": "dev-loop-shared-branch",
      "name": "分岐と同じ工程に集まる再試行を分ける",
      "diagramType": "flowchart",
      "purpose": "複数の自己ループを向かい合う面へ分け、条件ごとの戻り先を追いやすくする。",
      "source": "flowchart TB\n  begin[\"受付\"]\n  review[\"確認と再試行の窓口\"]\n  done[\"受付済み\"]\n  worker[\"通知処理\"]\n  sent[\"送信済み\"]\n  begin --> review\n  review -->|再読| review\n  review -.->|再照会| review\n  review --> done\n  review --> worker\n  worker --> sent\n"
    },
    {
      "id": "dev-native-twelve-short",
      "name": "12参加者・短い名前",
      "diagramType": "sequenceDiagram",
      "purpose": "参加者が多い場合にも、短い名前を不必要に折り返さず列を詰める。",
      "source": "sequenceDiagram\nparticipant P0 as 受付\nparticipant P1 as 認証\nparticipant P2 as 注文\nparticipant P3 as 在庫\nparticipant P4 as 決済\nparticipant P5 as 配送\nparticipant P6 as 通知\nparticipant P7 as 監査\nparticipant P8 as 運用\nparticipant P9 as 請求\nparticipant P10 as 分析\nparticipant P11 as 顧客\nP0->>P1: 内容を確認する\nP1->>P11: 調査結果と判断内容を全体へ通知\n"
    },
    {
      "id": "dev-native-twelve-fragments",
      "name": "12参加者・条件分岐と並行処理",
      "diagramType": "sequenceDiagram",
      "purpose": "参加者、活性区間、条件分岐、並行処理を保ちながら紙面幅を使う。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nparticipant P10 as 分析基盤\nparticipant P11 as 顧客窓口\nP0->>P1: 内容を確認する\nP1->>P11: 調査結果と判断内容を全体へ通知\nactivate P1\nalt 内容が確認できる\nP1->>P2: 注文を登録\nP2-->>P1: 登録結果\nelse 再調査が必要\nP1-->>P0: 理由を通知\nend\npar 監査\nP1->>P7: 記録を保存\nand 配信\nP1->>P6: 結果を通知\nend\ndeactivate P1\n"
    },
    {
      "id": "dev-native-twelve-explicit",
      "name": "12参加者・作者指定の改行",
      "diagramType": "sequenceDiagram",
      "purpose": "原稿に書かれた改行を保持し、余白を調整する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付<br/>窓口\nparticipant P1 as 認証<br/>基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nparticipant P10 as 分析基盤\nparticipant P11 as 顧客窓口\nP0->>P1: 内容を確認する\nP1->>P11: 調査結果と判断内容を全体へ通知\n"
    },
    {
      "id": "dev-native-state-review-lr",
      "name": "横向きの承認と差し戻し",
      "diagramType": "stateDiagram-v2",
      "purpose": "横向きの状態名と条件を読みやすく折り返し、方向と遷移を保持する。",
      "source": "stateDiagram-v2\n direction LR\n state \"申請内容を確認中\" as Review\n state \"担当者の承認待ち\" as Approval\n [*] --> Review\n Review --> Approval : 必要な情報が揃う\n Approval --> Review : 追加の調査が必要\n Approval --> [*]\n"
    },
    {
      "id": "dev-native-state-retry-note",
      "name": "再確認と注記を含む状態遷移",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態と条件の折り返し候補でも、注記と再確認の接続を変更しない。",
      "source": "stateDiagram-v2\n direction TB\n state \"支払いを確認する\" as Check\n state \"入金の確認が完了\" as Paid\n state \"再確認の依頼待ち\" as Retry\n [*] --> Check\n Check --> Paid : 支払いが確認できる\n Check --> Retry : 情報が不足している\n Retry --> Check : 追加情報を受け取る\n Paid --> [*]\n note right of Retry\n 原本を保持する\n end note\n"
    },
    {
      "id": "dev-native-state-nested",
      "name": "入れ子の状態と局所方向",
      "diagramType": "stateDiagram-v2",
      "purpose": "外側と内側の指定方向、開始・終了、状態の所属を保持する。",
      "source": "stateDiagram-v2\n direction TB\n state \"公開の準備段階\" as Preparing {\n direction LR\n state \"原稿の確認中\" as Review\n state \"配信の承認待ち\" as Approval\n [*] --> Review\n Review --> Approval : 確認が完了\n Approval --> [*]\n }\n state \"公開が完了した状態\" as Published\n [*] --> Preparing\n Preparing --> Published : 担当者が承認する\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-review-rl",
      "name": "右から左の承認と差し戻し",
      "diagramType": "stateDiagram-v2",
      "purpose": "右から左への遷移と戻り先を保持する。",
      "source": "stateDiagram-v2\n direction RL\n state \"編集内容を確認中\" as Review\n state \"公開の承認待ち\" as Approval\n state \"公開済みの原稿\" as Published\n [*] --> Review\n Review --> Approval : 内容の確認が完了\n Approval --> Review : 修正箇所を差し戻す\n Approval --> Published : 担当者が承認\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-choice",
      "name": "条件による承認と再確認",
      "diagramType": "stateDiagram-v2",
      "purpose": "選択状態の菱形と分岐条件を保持する。",
      "source": "stateDiagram-v2\n direction LR\n state \"申請内容を確認中\" as Review\n state Check <<choice>>\n state \"公開の承認待ち\" as Approval\n state \"追加情報を受付\" as Correction\n state \"公開を完了した状態\" as Published\n [*] --> Review\n Review --> Check : 確認結果\n Check --> Approval : 問題が見つからない\n Check --> Correction : 追加情報が必要\n Correction --> Review : 再確認を依頼\n Approval --> Published : 担当者が承認\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-release",
      "name": "公開準備の四段階と差し戻し",
      "diagramType": "stateDiagram-v2",
      "purpose": "長い横方向の状態列と二つの差し戻しを保持する。",
      "source": "stateDiagram-v2\n direction LR\n state \"公開条件を確認中\" as Check\n state \"担当者の承認待ち\" as Approval\n state \"公開時刻まで待機\" as Ready\n state \"公開が完了した状態\" as Live\n [*] --> Check\n Check --> Approval : 条件を満たす\n Approval --> Check : 修正が必要\n Approval --> Ready : 担当者が承認\n Ready --> Check : 原稿を変更\n Ready --> Live : 予定時刻に到達\n Live --> [*]\n"
    },
    {
      "id": "dev-state-compact-retry-tb",
      "name": "上から下への照合と再試行",
      "diagramType": "stateDiagram-v2",
      "purpose": "縦方向の状態と自己遷移を保ち、横方向の候補に変更しない。",
      "source": "stateDiagram-v2\n direction TB\n state \"照合結果を確認中\" as Check\n state \"再試行を待機\" as Retry\n state \"取引を記録\" as Save\n [*] --> Check\n Check --> Retry : 通信を再確認\n Retry --> Retry : 通信が利用できない\n Retry --> Check : 再試行を開始\n Check --> Save : 照合が完了\n Save --> [*]\n"
    },
    {
      "id": "dev-state-compact-identifiers",
      "name": "識別子を含む状態名",
      "diagramType": "stateDiagram-v2",
      "purpose": "英語の識別子を単語途中で分割しない。",
      "source": "stateDiagram-v2\n direction LR\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証結果を記録\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-compact-explicit",
      "name": "作者が指定した改行と条件",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者による表示改行と状態間の接続を保持する。",
      "source": "stateDiagram-v2\n direction LR\n state \"申請内容を<br/>確認中\" as Review\n state \"公開の<br/>承認待ち\" as Approval\n state \"公開済みの<br/>原稿\" as Published\n [*] --> Review\n Review --> Approval : 内容の確認が<br/>完了\n Approval --> Review : 修正箇所を<br/>差し戻す\n Approval --> Published : 担当者が承認\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-fork-join",
      "name": "並行確認の分岐と合流",
      "diagramType": "stateDiagram-v2",
      "purpose": "フォーク・ジョインの太い形状と三つの経路を保持する。",
      "source": "stateDiagram-v2\n direction LR\n state Fork <<fork>>\n state Join <<join>>\n state \"内容を確認する\" as Content\n state \"公開条件を確認する\" as Policy\n state \"公開を完了する\" as Published\n [*] --> Fork\n Fork --> Content\n Fork --> Policy\n Content --> Join : 内容の確認が完了\n Policy --> Join : 条件の確認が完了\n Join --> Published : すべての確認が完了\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-note-control",
      "name": "注記のある状態を保持",
      "diagramType": "stateDiagram-v2",
      "purpose": "注記がある原稿は配置方式の追加比較対象にせず、従来の表示を保つ。",
      "source": "stateDiagram-v2\n direction LR\n state \"確認中の原稿\" as Review\n state \"承認済み\" as Approved\n [*] --> Review\n note right of Review\n  原本は変更しない\n end note\n Review --> Approved : 担当者が承認\n Approved --> [*]\n"
    },
    {
      "id": "dev-state-compact-nested-control",
      "name": "入れ子と局所方向を保持",
      "diagramType": "stateDiagram-v2",
      "purpose": "入れ子では従来の配置を使い、内部の方向と所属を保つ。",
      "source": "stateDiagram-v2\n direction LR\n state \"公開の準備\" as Preparation {\n  direction TB\n  state \"原稿を確認\" as Review\n  state \"承認を待機\" as Approval\n  [*] --> Review\n  Review --> Approval : 確認済み\n  Approval --> [*] : 承認済み\n }\n state \"公開済み\" as Published\n [*] --> Preparation\n Preparation --> Published\n Published --> [*]\n"
    },
    {
      "id": "dev-state-compact-small-control",
      "name": "短い三状態の対照",
      "diagramType": "stateDiagram-v2",
      "purpose": "既に紙面内に収まる図を不必要に組み直さない。",
      "source": "stateDiagram-v2\n direction TB\n [*] --> 受付\n 受付 --> 確認\n 確認 --> 完了\n 完了 --> [*]\n"
    },
    {
      "id": "dev-er-display-identifiers-lr",
      "name": "横向きER・長い属性名",
      "diagramType": "erDiagram",
      "purpose": "camelCaseの語境界で属性名を表示上折り返す。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ PAYMENT : records\n ACCOUNT {\n  string accountIdentifier PK\n  string customerIdentifier FK\n }\n PAYMENT {\n  string paymentIdentifier PK\n  datetime receivedAt\n }\n"
    },
    {
      "id": "dev-er-display-identifiers-rl",
      "name": "逆向きER・長い属性名",
      "diagramType": "erDiagram",
      "purpose": "右から左への順番を保持して表を整える。",
      "source": "erDiagram\n direction RL\n ACCOUNT ||--o{ PAYMENT : records\n ACCOUNT {\n  string accountIdentifier PK\n  string customerIdentifier FK\n }\n PAYMENT {\n  string paymentIdentifier PK\n  datetime receivedAt\n }\n"
    },
    {
      "id": "dev-er-display-dashed-lr",
      "name": "ER・非識別関係と複数キー",
      "diagramType": "erDiagram",
      "purpose": "破線と両端の多重度、複数キーの文字を保持する。",
      "source": "erDiagram\n direction LR\n ACCOUNT }|..|{ PAYMENT : records\n ACCOUNT {\n  string accountIdentifier PK\n  string customerIdentifier FK, UK\n }\n PAYMENT {\n  string paymentIdentifier PK\n  datetime receivedAt\n }\n"
    },
    {
      "id": "dev-er-display-explicit-labels",
      "name": "ER・作者が指定した別名の改行",
      "diagramType": "erDiagram",
      "purpose": "明示した表示名の改行を尊重し、自動表再配置から除外する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ PAYMENT : records\n ACCOUNT[\"利用者<br/>口座\"] {\n  string id PK\n }\n PAYMENT[\"受付<br/>支払い\"] {\n  string id PK\n }\n"
    },
    {
      "id": "dev-er-display-cycle",
      "name": "ER・循環する参照",
      "diagramType": "erDiagram",
      "purpose": "直線の単純な連鎖以外は元の表配置を維持する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ PAYMENT : records\n PAYMENT }o..|| ACCOUNT : refers\n ACCOUNT {\n  string id PK\n }\n PAYMENT {\n  string id PK\n  string accountId FK\n }\n"
    },
    {
      "id": "dev-er-caption-branch-tb",
      "name": "ER・長い関係名を持つ分岐",
      "diagramType": "erDiagram",
      "purpose": "表の属性を保ち、和文の関係名だけを公開記法で折り返す。",
      "source": "erDiagram\n direction TB\n ACCOUNT ||--o{ PAYMENT : \"購入内容を受け付けて履歴として保存する\"\n ACCOUNT ||--o{ REFUND : \"確定した内容を確認して返金を記録する\"\n ACCOUNT {\n  string id PK\n }\n PAYMENT {\n  string id PK\n }\n REFUND {\n  string id PK\n }\n"
    },
    {
      "id": "dev-er-caption-relation-only",
      "name": "ER・属性のない関係図",
      "diagramType": "erDiagram",
      "purpose": "属性のない箱は既存Mermaid配置を使い、関係名を折り返す。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ PAYMENT : \"外部の決済サービスが処理結果を通知する\"\n"
    },
    {
      "id": "dev-er-display-styled-chain",
      "name": "ER・明示した配色と属性名",
      "diagramType": "erDiagram",
      "purpose": "再配置しても作者が指定した箱の配色を保持する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ PAYMENT : records\n ACCOUNT {\n  string accountIdentifier PK\n  string customerIdentifier FK\n }\n PAYMENT {\n  string paymentIdentifier PK\n  datetime receivedAt\n }\n style ACCOUNT fill:#eef6ee,stroke:#315d42\n style PAYMENT fill:#fff8ee,stroke:#59492c\n"
    },
    {
      "id": "dev-seq-fragment-twelve",
      "name": "12参加者の照合と並行処理",
      "diagramType": "sequenceDiagram",
      "purpose": "分岐条件が一字ずつの長い縦列になるケースで、参加者の文字幅とメッセージの幅を配分する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nparticipant P10 as 分析基盤\nparticipant P11 as 顧客窓口\nP0->>P1: 申請内容を確認\nP1->>P11: 検証の完了を全体へ通知\nactivate P1\nalt 内容の確認が完了\nP1->>P2: 申請を登録\nP2-->>P1: 登録結果\nelse 追加の確認が必要\nP1-->>P0: 理由を通知\nend\npar 記録を保存\nP1->>P7: 調査結果を記録\nand 関係者へ通知\nP1->>P6: 確認結果を通知\nend\ndeactivate P1\n"
    },
    {
      "id": "dev-seq-critical-ten",
      "name": "10参加者の排他区間と例外",
      "diagramType": "sequenceDiagram",
      "purpose": "criticalとoptionの意味、区間境界、矢頭と破線を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nP0->>P1: 受付内容を照合\nP1->>P9: 受付番号を連絡\ncritical 台帳を排他更新\nP1->>P2: 更新を依頼\nP2-->>P1: 更新結果\noption 競合を検出\nP1-->>P0: 再実行を依頼\noption 接続を確認できない\nP1->>P8: 調査を依頼\nend\nP1->>P7: 処理結果を記録\n"
    },
    {
      "id": "dev-seq-nested-eight",
      "name": "8参加者の再試行と分岐",
      "diagramType": "sequenceDiagram",
      "purpose": "入れ子のloopとaltを残し、活性区間と完了条件を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nP0->>P1: 入力内容を確認\nactivate P1\nloop 確認が完了するまで\nP1->>P2: 最新情報を照会\nalt 情報を取得できる\nP2-->>P1: 照会結果を返す\nelse 再試行を待つ\nP2-->>P1: 待機時間を返す\nend\nend\nP1->>P7: 確認結果を保存\ndeactivate P1\nP1-->>P0: 処理結果を返す\n"
    },
    {
      "id": "dev-seq-parallel-eight",
      "name": "8参加者の三つの並行区間",
      "diagramType": "sequenceDiagram",
      "purpose": "三つの並行区間と応答メッセージを原文順に保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nP0->>P1: 依頼内容を確認\npar 記録の準備\nP1->>P2: 保存を依頼\nP2-->>P1: 保存結果\nand 通知の準備\nP1->>P6: 配信を依頼\nP6-->>P1: 配信結果\nand 監査の準備\nP1->>P7: 照合を依頼\nP7-->>P1: 照合結果\nend\nP1-->>P0: 確認結果を返す\n"
    },
    {
      "id": "dev-seq-self-six",
      "name": "6参加者の自己呼び出しと活性区間",
      "diagramType": "sequenceDiagram",
      "purpose": "自己メッセージの折れ曲がり、入れ子の活性区間と条件付き通知を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>+P1: 受付内容を確認\nP1->>+P1: 照合結果を整理\nP1-->>-P1: 整理結果\nopt 追加の確認が必要\nP1->>+P2: 調査を依頼\nP2-->>-P1: 調査結果\nend\nP1->>P5: 配送予定を通知\nP1-->>-P0: 完了を通知\n"
    },
    {
      "id": "dev-seq-human-eight",
      "name": "人とシステムを含む8参加者",
      "diagramType": "sequenceDiagram",
      "purpose": "棒人間と担当者名の余白、条件分岐、利用者への応答を保持する。",
      "source": "sequenceDiagram\nactor P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nactor P7 as 監査記録\nP0->>P1: 相談内容を登録\nP1->>P7: 担当者へ相談\nalt 内容を確認できる\nP7-->>P1: 対応内容を返す\nP1->>P2: 受付を記録\nelse 追加説明が必要\nP7-->>P0: 詳細を確認\nend\nP1-->>P0: 受付結果を連絡\n"
    },
    {
      "id": "dev-seq-notes-ten",
      "name": "10参加者の注記と差し戻し",
      "diagramType": "sequenceDiagram",
      "purpose": "区間外の全体注記と区間内の注記を保持し、長いメッセージの欠落を防ぐ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nparticipant P8 as 運用管理\nparticipant P9 as 請求管理\nNote over P0,P9: この例の情報は架空の検証用データ\nP0->>P1: 更新内容を確認\nalt 更新してよい\nP1->>P2: 対象を更新\nNote over P1,P2: 元の記録を保持\nP2-->>P1: 更新結果\nelse 追加の承認が必要\nP1->>P8: 担当者へ相談\nend\nP1-->>P0: 確認結果を返す\n"
    },
    {
      "id": "dev-seq-explicit-twelve",
      "name": "12参加者の明示改行と英文",
      "diagramType": "sequenceDiagram",
      "purpose": "作者が指定した名前とメッセージの改行、英文識別子、空行を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付<br/>窓口\nparticipant P1 as 認証<br/>基盤\nparticipant P2 as 注文<br/>受付\nparticipant P3 as 在庫<br/>管理\nparticipant P4 as 決済<br/>処理\nparticipant P5 as 配送<br/>手配\nparticipant P6 as 通知<br/>配信\nparticipant P7 as 監査<br/>記録\nparticipant P8 as 運用<br/>管理\nparticipant P9 as 請求<br/>管理\nparticipant P10 as 分析<br/>基盤\nparticipant P11 as 顧客<br/>窓口\nP0->>P1: 内容を<br/>確認する\nP1->>P11: VerificationService result\n\nalt 確認できる<br/>場合だけ\nP1->>P2: 登録する<br/>内容を確認\nP2-->>P1: 登録結果\nelse 再確認が必要\nP1-->>P0: 理由を<br/>通知する\nend\nP1->>P7: 記録を保存\n"
    },
    {
      "id": "dev-c4-one-authored-caption",
      "name": "一つの接続名だけ位置を指定",
      "diagramType": "C4Container",
      "purpose": "The authored caption offset and explicit two-column layout remain intact. A bounded native-width candidate reclaims only unused outer boundary inset, clears the A5 caption/node contact and retains the physical type size. The clean A4 drawing remains unchanged; fixed layout, explicit padding and unmeasured boundary headings retain their preceding result.",
      "source": "C4Container\n  System_Boundary(search, \"文書検索システム\") {\n    ContainerDb(db, \"文書台帳\", \"SQL\", \"原本の情報を保持\")\n    Container(worker, \"索引作成\", \"Worker\", \"更新差分を反映\")\n    ContainerDb(index, \"検索索引\", \"Search\", \"検索用に整形\")\n    Container(api, \"照会API\", \"Web\", \"検索条件を受理\")\n  }\n  Rel(db, worker, \"更新差分\")\n  Rel(worker, index, \"索引を更新\")\n  Rel(api, index, \"検索を実行\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n\nUpdateRelStyle(db, worker, $offsetX=\"0\", $offsetY=\"-36\")\n"
    },
    {
      "id": "dev-c4-colour-with-auto-caption",
      "name": "色を指定した接続名を自動配置",
      "diagramType": "C4Container",
      "purpose": "作者が明示した位置・色を保ち、位置を指定していない接続名を線と箱から離して配置する。",
      "source": "C4Container\n  System_Boundary(search, \"文書検索システム\") {\n    ContainerDb(db, \"文書台帳\", \"SQL\", \"原本の情報を保持\")\n    Container(worker, \"索引作成\", \"Worker\", \"更新差分を反映\")\n    ContainerDb(index, \"検索索引\", \"Search\", \"検索用に整形\")\n    Container(api, \"照会API\", \"Web\", \"検索条件を受理\")\n  }\n  Rel(db, worker, \"更新差分\")\n  Rel(worker, index, \"索引を更新\")\n  Rel(api, index, \"検索を実行\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n\nUpdateRelStyle(db, worker, $textColor=\"#294f42\", $lineColor=\"#294f42\")\n"
    },
    {
      "id": "dev-c4-safe-authored-caption",
      "name": "上段の固定位置と自動配置を併用",
      "diagramType": "C4Container",
      "purpose": "作者が明示した位置・色を保ち、位置を指定していない接続名を線と箱から離して配置する。",
      "source": "C4Container\n  System_Boundary(search, \"文書検索システム\") {\n    ContainerDb(db, \"文書台帳\", \"SQL\", \"原本の情報を保持\")\n    Container(worker, \"索引作成\", \"Worker\", \"更新差分を反映\")\n    ContainerDb(index, \"検索索引\", \"Search\", \"検索用に整形\")\n    Container(api, \"照会API\", \"Web\", \"検索条件を受理\")\n  }\n  Rel(db, worker, \"更新差分\")\n  Rel(worker, index, \"索引を更新\")\n  Rel(api, index, \"検索を実行\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n\nUpdateRelStyle(db, worker, $offsetX=\"0\", $offsetY=\"-80\")\n"
    },
    {
      "id": "dev-c4-positional-colour",
      "name": "位置引数による色指定と自動配置",
      "diagramType": "C4Container",
      "purpose": "作者が明示した位置・色を保ち、位置を指定していない接続名を線と箱から離して配置する。",
      "source": "C4Container\n  System_Boundary(search, \"文書検索システム\") {\n    ContainerDb(db, \"文書台帳\", \"SQL\", \"原本の情報を保持\")\n    Container(worker, \"索引作成\", \"Worker\", \"更新差分を反映\")\n    ContainerDb(index, \"検索索引\", \"Search\", \"検索用に整形\")\n    Container(api, \"照会API\", \"Web\", \"検索条件を受理\")\n  }\n  Rel(db, worker, \"更新差分\")\n  Rel(worker, index, \"索引を更新\")\n  Rel(api, index, \"検索を実行\")\n  UpdateLayoutConfig($c4ShapeInRow=\"2\", $c4BoundaryInRow=\"1\")\n\nUpdateRelStyle(db, worker, \"#294f42\", \"#294f42\")\n"
    },
    {
      "id": "dev-state-identifier-auto",
      "name": "長い識別子と向きの自動比較",
      "diagramType": "stateDiagram-v2",
      "purpose": "横向きの原稿で縦方向も比較し、長い識別子の途中を分断しない。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証結果を記録\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-identifier-implicit",
      "name": "別名を持たない状態ID",
      "diagramType": "stateDiagram-v2",
      "purpose": "表示名として使われる状態IDの実測幅を確保する。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n [*] --> AuthenticationService\n AuthenticationService --> AccountTokenValidation : token received\n AccountTokenValidation --> AuditHistoryRecorder : token verified\n AuditHistoryRecorder --> [*]\n"
    },
    {
      "id": "dev-state-identifier-description",
      "name": "状態の説明行に長い識別子を書く",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態の説明記法でも見えている単語を測り、IDの長さへ依存しない。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n Auth : AuthenticationService\n Verify : TokenValidator\n Save : AuditHistoryRecorder\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-identifier-bt",
      "name": "下から上へ進む識別子の状態",
      "diagramType": "stateDiagram-v2",
      "purpose": "下から上への方向を保持し、長い単語を切らずに表示する。",
      "source": "stateDiagram-v2\n direction BT\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Verify\n [*] --> Auth\n Auth --> Verify : validation complete\n Verify --> [*]\n"
    },
    {
      "id": "dev-state-identifier-explicit",
      "name": "作者指定の識別子の改行",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者が指定した改行を保ち、追加の途中改行を避ける。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"Authentication<br/>Service\" as Auth\n state \"Token<br/>Validator\" as Verify\n state \"AuditHistory<br/>Recorder\" as Save\n [*] --> Auth\n Auth --> Verify : token<br/>received\n Verify --> Save : token<br/>verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-identifier-edge",
      "name": "遷移条件の長い識別子",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態名だけでなく遷移条件の識別子幅も確保する。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"受付\" as Auth\n state \"確認\" as Verify\n state \"保存\" as Save\n [*] --> Auth\n Auth --> Verify : AuthenticationResultAvailable\n Verify --> Auth : ReauthenticationRequired\n Verify --> Save : AuthorizationResultRecorded\n Save --> [*]\n"
    },
    {
      "id": "dev-state-identifier-nested",
      "name": "複合状態の識別子と内部方向",
      "diagramType": "stateDiagram-v2",
      "purpose": "複合状態の所属と内部方向を保ち、表示される状態名を測る。",
      "source": "stateDiagram-v2\n direction LR\n state \"AuthenticationService\" as Process {\n  direction TB\n  state \"AccountTokenValidation\" as Verify\n  state \"AuditHistoryRecorder\" as Save\n  [*] --> Verify\n  Verify --> Save : verified\n  Save --> [*]\n }\n [*] --> Process\n Process --> Complete\n"
    },
    {
      "id": "dev-state-identifier-note-style",
      "name": "識別子と注記・作者の配色",
      "diagramType": "stateDiagram-v2",
      "purpose": "注記と作者が指定した色を保ち、識別子の実測幅だけを調整する。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"AuthenticationService\" as Auth\n state \"AccountTokenValidation\" as Verify\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> [*]\n note right of Verify\n  認証結果を確認する\n end note\n classDef confirmed fill:#eff6ff,stroke:#234567,color:#142536\n class Verify confirmed\n"
    },
    {
      "id": "dev-state-identifier-rl",
      "name": "右から左へ進む識別子の状態",
      "diagramType": "stateDiagram-v2",
      "purpose": "RL方向を保持し、長い単語を切らずに表示する。",
      "source": "stateDiagram-v2\n direction RL\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Verify\n [*] --> Auth\n Auth --> Verify : validation complete\n Verify --> [*]\n"
    },
    {
      "id": "dev-state-identifier-tb",
      "name": "上から下へ進む長い識別子の状態",
      "diagramType": "stateDiagram-v2",
      "purpose": "TB方向を保持し、長い単語を切らずに表示する。",
      "source": "stateDiagram-v2\n direction TB\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Verify\n [*] --> Auth\n Auth --> Verify : validation complete\n Verify --> [*]\n"
    },
    {
      "id": "dev-seq-opt-two-short",
      "name": "2参加者の短い照合と条件見出し",
      "diagramType": "sequenceDiagram",
      "purpose": "参加者が少ない場合でも短い矢印の条件見出しを一文字の縦列にしない。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nopt 追加の確認が必要\nP0->>P1: 照合\nP1-->>P0: 結果\nend\n"
    },
    {
      "id": "dev-seq-opt-three-empty-lines",
      "name": "3参加者の条件と明示した空行",
      "diagramType": "sequenceDiagram",
      "purpose": "作者が指定した空行と注記の改行を保持し、条件名の幅を確保する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nP0->>P1: 受付\n\nopt 管理者の確認が必要\nP1->>P2: 確認\nP2-->>P1: 承認\nend\n\nNote over P0,P2: 原稿の改行を<br/><br/>そのまま保持\nP1-->>P0: 完了\n"
    },
    {
      "id": "dev-seq-nested-four-short",
      "name": "4参加者の入れ子と短い返信",
      "diagramType": "sequenceDiagram",
      "purpose": "loopとaltとelseを入れ子のまま保ち、各条件の読みやすさを比較する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nP0->>+P1: 開始\nloop 結果が確定するまで\nalt 対象が存在する\nP1->>P2: 検索\nP2-->>P1: 結果\nelse 再調査が必要\nP1->>P3: 調査\nP3-->>P1: 報告\nend\nend\nP1-->>-P0: 完了\n"
    },
    {
      "id": "dev-seq-critical-six-short",
      "name": "6参加者の排他区間と例外",
      "diagramType": "sequenceDiagram",
      "purpose": "criticalとoption、活性区間、成功と例外の返信を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>+P1: 確認\ncritical 対象を更新できる\nP1->>P2: 更新\nP2-->>P1: 結果\noption 競合が発生する\nP1->>P4: 記録\nP4-->>P1: 確認\noption 接続が失われる\nP1--xP5: 中止\nend\nP1-->>-P0: 完了\n"
    },
    {
      "id": "dev-seq-authored-four-fragments",
      "name": "4参加者の作者指定改行",
      "diagramType": "sequenceDiagram",
      "purpose": "名前・条件・メッセージ・注記に指定した改行と空行を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証<br/>基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nopt 承認済み<br/><br/>の場合\nP0->>P1: 記録を<br/>照合する\nNote over P1,P2: 元の<br/><br/>記録を保持\nP1-->>P0: 確認<br/>完了\nend\n\nP0->>P3: 結果を通知\n"
    },
    {
      "id": "dev-seq-english-six-caption",
      "name": "6参加者の英文条件と識別子",
      "diagramType": "sequenceDiagram",
      "purpose": "英文の単語や識別子を欠落させず、作者のハイフンを保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nopt AuthenticationService is ready\nP1->>P2: verify\nP2-->>P1: result\nend\nloop pre-approved records remain\nP1->>P3: update\nP3-->>P1: saved\nend\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-par-break-five",
      "name": "5参加者の並行区間と中止",
      "diagramType": "sequenceDiagram",
      "purpose": "parとandとbreakの境界を保持し、線種と非同期矢印を変えない。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\npar 在庫を照会する\nP0-)P1: 照会\nP1--)P0: 結果\nand 支払いを確認する\nP0->>P2: 確認\nP2-->>P0: 結果\nend\nbreak 処理を中止する\nP0-xP3: 中止\nP3--xP0: 受付\nend\nP0->>P4: 記録\n"
    },
    {
      "id": "dev-seq-note-eight-opt",
      "name": "8参加者の短い条件区間と全体注記",
      "diagramType": "sequenceDiagram",
      "purpose": "複数列の注記と自己メッセージの形を保持して幅を配分する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nNote over P0,P7: この例の情報は架空の検証用データ\nP0->>+P1: 受付\nP1->>+P1: 記録\nP1-->>-P1: 結果\nopt 確認の継続が必要\nP1->>P2: 調査\nP2-->>P1: 回答\nend\nP1->>P7: 通知\nP1-->>-P0: 完了\n"
    },
    {
      "id": "dev-state-fit-camel-lr",
      "name": "LRで読む複合識別子",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction LR\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Check\n [*] --> Auth\n Auth --> Check : request accepted\n Check --> [*]\n"
    },
    {
      "id": "dev-state-fit-camel-rl",
      "name": "RLで読む複合識別子",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction RL\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Check\n [*] --> Auth\n Auth --> Check : request accepted\n Check --> [*]\n"
    },
    {
      "id": "dev-state-fit-acronym-lr",
      "name": "略語の境界を保つ状態名",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction LR\n state \"HTTPRequestAuthenticationService\" as Request\n state \"JSONResponseValidationService\" as Response\n [*] --> Request\n Request --> Response : accepted\n Response --> [*]\n"
    },
    {
      "id": "dev-state-fit-snake-rl",
      "name": "アンダースコアを残す状態名",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction RL\n state \"authentication_service_account_registration\" as Auth\n state \"account_token_validation\" as Verify\n [*] --> Auth\n Auth --> Verify : accepted\n Verify --> [*]\n"
    },
    {
      "id": "dev-state-fit-edge-lr",
      "name": "遷移条件の複合識別子",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction LR\n state \"RequestValidationService\" as A\n state \"ResultRecordingService\" as B\n [*] --> A\n A --> B : AuthenticationResultAvailable\n B --> [*]\n"
    },
    {
      "id": "dev-state-fit-authored-rl",
      "name": "作者の改行を保つ対照",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction RL\n state \"Authentication<br/>ServiceAccountRegistration\" as A\n state \"AccountToken<br/>Validation\" as B\n [*] --> A\n A --> B : validation complete\n B --> [*]\n"
    },
    {
      "id": "dev-state-fit-unbroken-lr",
      "name": "分割できない単語の制約",
      "diagramType": "stateDiagram-v2",
      "purpose": "The two-state horizontal chain fits A5 without splitting its opaque labels. Initial and final markers move above and below the state row; state order, transition direction, complete text and the configured physical type floor remain intact. A4 and explicit layout controls retain their prior geometry.",
      "source": "stateDiagram-v2\n direction LR\n state \"AUTHENTICATIONSERVICEREGISTRATION\" as A\n state \"AUTHORIZATIONVALIDATIONSERVICE\" as B\n [*] --> A\n A --> B : accepted\n B --> [*]\n"
    },
    {
      "id": "dev-state-fit-vertical-tb",
      "name": "縦方向を保つ対照",
      "diagramType": "stateDiagram-v2",
      "purpose": "作者の方向と識別子を保ち、自然な単語境界だけで紙面に合わせる。",
      "source": "stateDiagram-v2\n direction TB\n state \"AuthenticationServiceAccountRegistration\" as Auth\n state \"AccountTokenValidation\" as Check\n [*] --> Auth\n Auth --> Check : request accepted\n Check --> [*]\n"
    },
    {
      "id": "dev-state-fit-japanese-audit-auto",
      "name": "和文の保存工程へ横幅を戻す",
      "diagramType": "stateDiagram-v2",
      "purpose": "縦向きを比較する際に和文へ横幅を戻し、短すぎる行の連続を避ける。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証履歴を保存\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-fit-japanese-result-auto",
      "name": "和文の記録工程へ横幅を戻す",
      "diagramType": "stateDiagram-v2",
      "purpose": "縦向きを比較する際に和文へ横幅を戻し、短すぎる行の連続を避ける。",
      "source": "stateDiagram-v2\n%% zugumi: orientation=auto\n direction LR\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証情報を記録\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-fit-description-lr",
      "name": "説明形式の状態名を自然に折る",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態名が一意に定まる平坦な原稿で、状態IDと遷移を保持した表示用の自然改行を比較する。",
      "source": "stateDiagram-v2\n direction LR\n Auth : AuthenticationServiceAccountRegistration\n Check : AccountTokenValidation\n [*] --> Auth\n Auth --> Check : accepted\n Check --> [*]\n"
    },
    {
      "id": "dev-state-fit-implicit-rl",
      "name": "暗黙の状態IDを表示だけ折り返す",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態名が一意に定まる平坦な原稿で、状態IDと遷移を保持した表示用の自然改行を比較する。",
      "source": "stateDiagram-v2\n direction RL\n [*] --> AuthenticationServiceAccountRegistration\n AuthenticationServiceAccountRegistration --> AccountTokenValidation : accepted\n AccountTokenValidation --> [*]\n"
    },
    {
      "id": "dev-state-fit-declared-lr",
      "name": "明示した状態IDを表示だけ折り返す",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態名が一意に定まる平坦な原稿で、状態IDと遷移を保持した表示用の自然改行を比較する。",
      "source": "stateDiagram-v2\n direction LR\n state AuthenticationServiceAccountRegistration\n state AccountTokenValidation\n [*] --> AuthenticationServiceAccountRegistration\n AuthenticationServiceAccountRegistration --> AccountTokenValidation : accepted\n AccountTokenValidation --> [*]\n"
    },
    {
      "id": "dev-state-fit-mixed-declarations-rl",
      "name": "宣言・説明・暗黙状態を混ぜた原稿",
      "diagramType": "stateDiagram-v2",
      "purpose": "状態名が一意に定まる平坦な原稿で、状態IDと遷移を保持した表示用の自然改行を比較する。",
      "source": "stateDiagram-v2\n direction RL\n state Auth\n Auth : AuthenticationServiceAccountRegistration\n [*] --> Auth\n Auth --> AccountTokenValidation : accepted\n AccountTokenValidation --> [*]\n"
    },
    {
      "id": "dev-seq-caption-alt-six",
      "name": "英文の選択条件と代替条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nalt AuthenticationService is ready\nP1->>P2: verify\nP2-->>P1: result\nelse AuthorizationService is ready\nP1->>P2: retry\nP2-->>P1: result\nend\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-caption-critical-six",
      "name": "英文の排他区間と例外条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-caption-nested-six",
      "name": "親区間を守る英文の入れ子条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P5: start\nloop processing remains\nP0->>P5: audit\nopt AuthenticationService is ready\nP1->>P2: verify\nP2-->>P1: result\nend\nP5-->>P0: checked\nend\n"
    },
    {
      "id": "dev-seq-caption-authored-six",
      "name": "識別子と空行の作者指定改行",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nopt Authentication<br/><br/>Service is ready\nP1->>P2: verify\nP2-->>P1: result\nend\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-caption-hyphen-six",
      "name": "ハイフンを含む英文条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nopt AuthorizationService is pre-approved\nP1->>P2: verify\nP2-->>P1: result\nend\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-caption-par-eight",
      "name": "並行区間と自己呼び出しの条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nparticipant P6 as 通知配信\nparticipant P7 as 監査記録\nP0->>P1: check\npar AuthenticationService is ready\nP1->>P2: verify\nP2-->>P1: result\nand NotificationService is ready\nP1->>P2: notify\nP2-->>P1: result\nend\nP1->>P1: cache\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-caption-edge-left-four",
      "name": "左端の区間へ片側の余白を配分",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nopt AuthenticationService is ready\nP0->>P1: verify\nP1-->>P0: result\nend\nP0->>P3: complete\n"
    },
    {
      "id": "dev-seq-caption-edge-right-four",
      "name": "右端の区間へ片側の余白を配分",
      "diagramType": "sequenceDiagram",
      "purpose": "条件の英字識別子を分断せず、元の参加者とイベントの意味を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nP0->>P2: check\nopt AuthenticationService is ready\nP2->>P3: verify\nP3-->>P2: result\nend\nP2-->>P0: complete\n"
    },
    {
      "id": "dev-state-marker-clearance-lr",
      "name": "戻り線と矢印に近い遷移条件",
      "diagramType": "stateDiagram-v2",
      "purpose": "遷移の線だけを文字の下で隠し、矢印・別の線・状態の位置を保持する。",
      "source": "stateDiagram-v2\n direction LR\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証履歴を記録\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-marker-clearance-rl",
      "name": "逆方向の矢印に近い遷移条件",
      "diagramType": "stateDiagram-v2",
      "purpose": "遷移の線だけを文字の下で隠し、矢印・別の線・状態の位置を保持する。",
      "source": "stateDiagram-v2\n direction RL\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証結果を記録\" as Save\n [*] --> Auth\n Auth --> Verify : token received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-state-marker-clearance-tb",
      "name": "縦方向の曲線と遷移条件",
      "diagramType": "stateDiagram-v2",
      "purpose": "遷移の線だけを文字の下で隠し、矢印・別の線・状態の位置を保持する。",
      "source": "stateDiagram-v2\n direction TB\n state \"AuthenticationService\" as Auth\n state \"TokenValidator\" as Verify\n state \"認証結果を記録\" as Save\n [*] --> Auth\n Auth --> Verify : request received\n Verify --> Auth : invalid token\n Verify --> Save : token verified\n Save --> [*]\n"
    },
    {
      "id": "dev-er-fit-audit-rl",
      "name": "監査ERの逆向き配置",
      "diagramType": "erDiagram",
      "purpose": "型・キーと属性名を同じ属性行内で上下に配置し、右から左の関係を保持する。",
      "source": "erDiagram\n direction RL\n OPERATOR ||--o{ AUDIT_EVENT : executes\n AUDIT_EVENT }o--|| DOCUMENT : targets\n OPERATOR {\n  string operatorIdentifier PK\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber\n }\n"
    },
    {
      "id": "dev-er-fit-fulfillment-rl",
      "name": "配送ERの逆向き配置",
      "diagramType": "erDiagram",
      "purpose": "4表の並びを反転せず、各属性の所属と多重度を保って幅を抑える。",
      "source": "erDiagram\n direction RL\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER {\n  string customerIdentifier PK\n }\n PURCHASE {\n  string purchaseIdentifier PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-er-fit-multiple-keys-lr",
      "name": "複数キーと非識別関係",
      "diagramType": "erDiagram",
      "purpose": "キーを省略せず属性に対応付け、破線と両端の多重度を保つ。",
      "source": "erDiagram\n direction LR\n CUSTOMER }|..o{ PURCHASE : places\n PURCHASE }o..|| SHIPMENT : divides\n SHIPMENT }|..o{ TRACKING_EVENT : records\n CUSTOMER {\n  string customerIdentifier PK, UK\n }\n PURCHASE {\n  string purchaseIdentifier FK, UK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-er-fit-comments-lr",
      "name": "属性の説明を含む監査ER",
      "diagramType": "erDiagram",
      "purpose": "型・キー・属性名・説明を元の属性行へ対応付ける。",
      "source": "erDiagram\n direction LR\n OPERATOR ||--o{ AUDIT_EVENT : executes\n AUDIT_EVENT }o--|| DOCUMENT : targets\n OPERATOR {\n  string operatorIdentifier PK \"担当者\"\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt \"操作日\"\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber \"改訂\"\n }\n"
    },
    {
      "id": "dev-er-fit-styled-lr",
      "name": "作者の配色を保つ配送ER",
      "diagramType": "erDiagram",
      "purpose": "作者が指定した面色、罫線色、文字色を保持する。",
      "source": "erDiagram\n direction LR\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER {\n  string customerIdentifier PK\n }\n PURCHASE {\n  string purchaseIdentifier PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n classDef accent fill:#eef4fa,stroke:#164b78,color:#18344e\n class CUSTOMER,SHIPMENT accent\n"
    },
    {
      "id": "dev-er-fit-authored-break-lr",
      "name": "作者が改行した表題",
      "diagramType": "erDiagram",
      "purpose": "Authored heading rows remain intact while the attribute layout fits both A4 and A5. Relationship endpoints, cardinalities, direction, and the accepted text-size floor are preserved.",
      "source": "erDiagram\n direction LR\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER[\"Customer<br/>Account\"] {\n  string customerIdentifier PK\n }\n PURCHASE {\n  string purchaseIdentifier PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-er-fit-branch-lr",
      "name": "分岐するERの保持",
      "diagramType": "erDiagram",
      "purpose": "The recognized three-table, two-leaf LR branch now fits A5 with measured cell padding. Table membership, attribute records, relationship labels, cardinalities, endpoint sides and leaf order are preserved. Fixed layout, explicit padding and unsupported branch shapes retain their existing behavior.",
      "source": "erDiagram\n direction LR\n OPERATOR ||--o{ AUDIT_EVENT : executes\n OPERATOR }o--|| DOCUMENT : targets\n OPERATOR {\n  string operatorIdentifier PK\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber\n }\n"
    },
    {
      "id": "dev-er-fit-cycle-lr",
      "name": "循環するERの保持",
      "diagramType": "erDiagram",
      "purpose": "The recognized three-table LR cycle keeps all three relationships and a separate lower return route while complete attribute records fit the page. Entity membership, record order, full labels, cardinality markers and line styles remain source-bound. Fixed layout, explicit padding and unsupported cycles retain their established behavior.",
      "source": "erDiagram\n direction LR\n OPERATOR ||--o{ AUDIT_EVENT : executes\n AUDIT_EVENT }o--|| DOCUMENT : targets\n DOCUMENT ||--o{ OPERATOR : reassigns\n OPERATOR {\n  string operatorIdentifier PK\n  string organizationIdentifier FK\n }\n AUDIT_EVENT {\n  string auditEventIdentifier PK\n  datetime operationRecordedAt\n }\n DOCUMENT {\n  string documentIdentifier PK\n  int currentRevisionNumber\n }\n"
    },
    {
      "id": "dev-er-fit-unbroken-lr",
      "name": "分割できない長い属性名",
      "diagramType": "erDiagram",
      "purpose": "自然な分割箇所のない属性を切断せず、用紙超過の診断を残す。",
      "source": "erDiagram\n direction LR\n CUSTOMER ||--o{ PURCHASE : places\n PURCHASE ||--|{ SHIPMENT : divides\n SHIPMENT ||--o{ TRACKING_EVENT : records\n CUSTOMER {\n  string xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx PK\n }\n PURCHASE {\n  string yyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyyy PK\n }\n SHIPMENT {\n  string shipmentIdentifier PK\n }\n TRACKING_EVENT {\n  string trackingEventIdentifier PK\n }\n"
    },
    {
      "id": "dev-seq-clearance-critical-left-six",
      "name": "左側の活性区間を避ける排他条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件見出しと活性区間を重ねず、原文と参加者範囲・時系列を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>+P1: check\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\nP1-->>-P0: complete\n"
    },
    {
      "id": "dev-seq-clearance-critical-right-six",
      "name": "右側の活性区間を避ける排他条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件見出しと活性区間を重ねず、原文と参加者範囲・時系列を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P2\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-clearance-critical-both-six",
      "name": "両側が活性中の排他条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件見出しと活性区間を重ねず、原文と参加者範囲・時系列を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-clearance-critical-nested-six",
      "name": "親区間を保持する活性中の条件",
      "diagramType": "sequenceDiagram",
      "purpose": "条件見出しと活性区間を重ねず、原文と参加者範囲・時系列を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P5: start\nloop processing remains\nP0->>P5: audit\nP0->>P1: check\nactivate P1\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P1\nP5-->>P0: complete\nend\n"
    },
    {
      "id": "dev-seq-clearance-authored-active-six",
      "name": "活性中の条件と作者指定の空行",
      "diagramType": "sequenceDiagram",
      "purpose": "条件見出しと活性区間を重ねず、原文と参加者範囲・時系列を保持する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\ncritical Reservation<br/><br/>Service is ready\nP1->>P2: reserve\nP2-->>P1: result\noption Reconciliation<br/><br/>Service is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-clearance-critical-long-six",
      "name": "空き幅を超える長い条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "A separate A5 candidate reserves measured space around the critical or loop keyword while preserving the selected physical text, complete conditions, source event order and authored rows. The prior candidate remains available; A4, fixed layout and explicit padding retain their established output.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\ncritical reservationreconciliationauthorisationservice is ready\nP1->>P2: reserve\nP2-->>P1: result\noption reservationreconciliationauthorisationservice is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-er-visible-only-one-lr",
      "name": "両端の多重度：必ず一つ",
      "diagramType": "erDiagram",
      "purpose": "左右の多重度を両端とも残し、関係名と背景が縦棒・円・枝を覆わないことを確認する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--|| LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-zero-or-one-lr",
      "name": "両端の多重度：ゼロまたは一つ",
      "diagramType": "erDiagram",
      "purpose": "左右の多重度を両端とも残し、関係名と背景が縦棒・円・枝を覆わないことを確認する。",
      "source": "erDiagram\n direction LR\n ACCOUNT |o--o| LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-one-or-more-lr",
      "name": "両端の多重度：一つ以上",
      "diagramType": "erDiagram",
      "purpose": "左右の多重度を両端とも残し、関係名と背景が縦棒・円・枝を覆わないことを確認する。",
      "source": "erDiagram\n direction LR\n ACCOUNT }|--|{ LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-zero-or-more-lr",
      "name": "両端の多重度：ゼロ以上",
      "diagramType": "erDiagram",
      "purpose": "左右の多重度を両端とも残し、関係名と背景が縦棒・円・枝を覆わないことを確認する。",
      "source": "erDiagram\n direction LR\n ACCOUNT }o--o{ LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-zero-or-more-rl",
      "name": "逆向きの多重度",
      "diagramType": "erDiagram",
      "purpose": "右から左の関係でも、開始側と終端側の円と枝を区別して保つ。",
      "source": "erDiagram\n direction RL\n ACCOUNT }o--o{ LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-zero-or-more-tb",
      "name": "縦向きの多重度",
      "diagramType": "erDiagram",
      "purpose": "方向を保持し、対象外の縦向きでは追加移動を行わず既存の意味と表示を保つ。",
      "source": "erDiagram\n direction TB\n ACCOUNT }o--o{ LEDGER : reconciles\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-long-label-lr",
      "name": "長い関係名と多重度",
      "diagramType": "erDiagram",
      "purpose": "長い関係名の文字を省略せず、紙面下限を守りながら多重度と分離する。",
      "source": "erDiagram\n direction LR\n ACCOUNT }o--o{ LEDGER : \"reconciles organization records\"\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-authored-label-lr",
      "name": "作者が改行した関係名",
      "diagramType": "erDiagram",
      "purpose": "作者の関係名の改行を保ち、文字と背景を別々に動かさない。",
      "source": "erDiagram\n direction LR\n ACCOUNT }o--o{ LEDGER : \"reconciles<br/>organization records\"\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-visible-duplicate-labels-lr",
      "name": "同名の関係を別の端点へ結ぶ",
      "diagramType": "erDiagram",
      "purpose": "同じ関係名を文字列で誤対応させず、それぞれの関係IDと多重度を保つ。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : records\n LEDGER }o--|| ARCHIVE : records\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n ARCHIVE {\n  string archiveIdentifier PK\n  datetime storedAt\n }\n"
    },
    {
      "id": "dev-er-visible-foreign-branch-lr",
      "name": "他の表と関係がある分岐",
      "diagramType": "erDiagram",
      "purpose": "The recognized four-table horizontal branch and continuation can use stacked attribute records within the page width. Datatypes, full attribute names, keys, comments and all relationships remain associated with their source entities. Fixed layout and explicit padding retain their guarded paths.",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : records\n ACCOUNT ||--o{ ARCHIVE : records\n LEDGER }o--|| REVIEW : reviewed\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n ARCHIVE {\n  string archiveIdentifier PK\n }\n REVIEW {\n  string reviewIdentifier PK\n }\n"
    },
    {
      "id": "dev-er-visible-parallel-lr",
      "name": "同じ二表を結ぶ平行関係",
      "diagramType": "erDiagram",
      "purpose": "既知の二表を結ぶ水平な二関係を区別し、別の関係の多重度も背景で覆わないよう文字と背景を配置する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-spacing-attributes-lr",
      "name": "並行関係の属性を列の余白とともに読む",
      "diagramType": "erDiagram",
      "purpose": "属性名を語の境目で折り、型・キーと列罫の間に空きを保つ。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n  datetime accountRegisteredAt\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n  string reconciliationStatus\n }\n"
    },
    {
      "id": "dev-er-spacing-attributes-rl",
      "name": "逆向きの並行関係と長い属性名",
      "diagramType": "erDiagram",
      "purpose": "右から左の接続と2本の関係名を保ちながら、同じ属性行を読みやすくする。",
      "source": "erDiagram\n direction RL\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n  datetime accountRegisteredAt\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n  string reconciliationStatus\n }\n"
    },
    {
      "id": "dev-er-spacing-comments-lr",
      "name": "説明付きの属性を同じ行内へまとめる",
      "diagramType": "erDiagram",
      "purpose": "説明列を含む属性では、上下配置を候補として比較し、説明を別の属性へ混ぜない。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK \"口座の識別番号\"\n  string organizationIdentifier FK \"所属する組織\"\n }\n LEDGER {\n  string ledgerIdentifier PK \"台帳の識別番号\"\n  datetime reconciledAt \"照合の完了日時\"\n }\n"
    },
    {
      "id": "dev-er-spacing-keys-rl",
      "name": "複数キーと4種類の多重度を保つ",
      "diagramType": "erDiagram",
      "purpose": "PK・FK・UKと区切りを残し、非識別関係や多重度を変えずに属性の列を整理する。",
      "source": "erDiagram\n direction RL\n ACCOUNT }|..o| LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK, UK\n  string organizationIdentifier FK, UK\n }\n LEDGER {\n  string ledgerIdentifier PK, FK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-er-spacing-styled-lr",
      "name": "作者の配色と太い罫線を保つ並行関係",
      "diagramType": "erDiagram",
      "purpose": "作者指定の文字・面・罫線の色と4pxの表罫線を保持し、線の太さを差し引いた文字の空きを確保する。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n classDef accountStyle fill:#eef4fa,stroke:#164b78,stroke-width:4px,color:#18344e\n classDef ledgerStyle fill:#f7f0e8,stroke:#7a4421,color:#503820\n class ACCOUNT accountStyle\n class LEDGER ledgerStyle\n"
    },
    {
      "id": "dev-er-spacing-authored-lr",
      "name": "作者が改行した表題の保持",
      "diagramType": "erDiagram",
      "purpose": "表題の明示改行がある構造では追加の表リフローを行わず、作者の行分けを保つ。",
      "source": "erDiagram\n direction LR\n ACCOUNT ||--o{ LEDGER : creates\n ACCOUNT }o..|| LEDGER : reviews\n ACCOUNT[\"利用者<br/>口座\"] {\n  string accountIdentifier PK\n  string organizationIdentifier FK\n }\n LEDGER[\"照合用<br/>台帳\"] {\n  string ledgerIdentifier PK\n  datetime reconciledAt\n }\n"
    },
    {
      "id": "dev-seq-identifier-acronym-both",
      "name": "両側が活性中の略語と条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "略語を途中で切らず、HTTP・Request・Readyの自然な境目を使う。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: result\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-left-active",
      "name": "左側が活性中の識別子",
      "diagramType": "sequenceDiagram",
      "purpose": "左側の活性区間を避け、既に読める単語と関係の位置を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-right-active",
      "name": "右側が活性中の識別子",
      "diagramType": "sequenceDiagram",
      "purpose": "右側の活性区間を避け、既に読める単語と関係の位置を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P2\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-authored-blank",
      "name": "識別子と作者が指定した空行",
      "diagramType": "sequenceDiagram",
      "purpose": "作者の改行と空行を保ち、同じ行の中の自動改行だけを調整する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical ReservationService<br/><br/>is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService<br/>is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-nested-active",
      "name": "親区間を保持する識別子",
      "diagramType": "sequenceDiagram",
      "purpose": "親の条件枠や隣の参加者を覆わずに子の条件名を読み分け、空白帯を調整してA5本文の高さに収める。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\nP1->>P3: inspect\nP3-->>P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: result\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: result\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-version-number",
      "name": "版番号を含む条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "版番号と単語の境目を使い、数字や文字を削除しない。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical RequestV2Handler is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ResponseV2Mapper is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-unbroken-control",
      "name": "分割境界がない大文字の条件",
      "diagramType": "sequenceDiagram",
      "purpose": "A separate A5 candidate reserves measured space around the critical or loop keyword while preserving the selected physical text, complete conditions, source event order and authored rows. The prior candidate remains available; A4, fixed layout and explicit padding retain their established output.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical RESERVATIONRECONCILIATIONAUTHSERVICE is ready\nP1->>P2: reserve\nP2-->>P1: result\noption RESERVATIONRECONCILIATIONAUTHSERVICE is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-identifier-par-active",
      "name": "並行区間の識別子",
      "diagramType": "sequenceDiagram",
      "purpose": "並行区間の所属と時系列を保ち、条件名を自然な語境界で読む。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\npar HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: result\nand XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-middle-both",
      "name": "中央の両側活性と列間の余白",
      "diagramType": "sequenceDiagram",
      "purpose": "中央の条件名に必要な幅を確保し、隣接する参加者の順序を保つ。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical AllocationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationWorker is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-right-both",
      "name": "右寄りの両側活性",
      "diagramType": "sequenceDiagram",
      "purpose": "Natural identifier boundaries clear the A5 condition captions without smaller type or new message contacts. The existing A4 drawing remains unchanged.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P3: check\nactivate P3\nactivate P4\ncritical ReservationService is ready\nP3->>P4: reserve\nP4-->>P3: result\noption ReconciliationService is ready\nP3->>P4: repair\nP4-->>P3: result\nend\ndeactivate P4\ndeactivate P3\nP3-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-left-both",
      "name": "左寄りの両側活性",
      "diagramType": "sequenceDiagram",
      "purpose": "Condition captions retain their words and physical text size while participant spacing and distant message labels are adjusted together. The final measured layout clears caption and message contacts on both A4 and A5.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP5->>P0: check\nactivate P0\nactivate P1\ncritical ReservationService is ready\nP0->>P1: reserve\nP1-->>P0: result\noption ReconciliationService is ready\nP0->>P1: repair\nP1-->>P0: result\nend\ndeactivate P1\ndeactivate P0\nP0-->>P5: complete\n"
    },
    {
      "id": "dev-seq-lane-authored-blank",
      "name": "作者の空行と条件枠のタブ",
      "diagramType": "sequenceDiagram",
      "purpose": "作者の3行と中間の空行を保持し、タブ右の余白を使って次のメッセージと接触しない位置に置く。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical AllocationService<br/><br/>is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService<br/>is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-nested-control",
      "name": "入れ子の条件枠の保護",
      "diagramType": "sequenceDiagram",
      "purpose": "親子の枠の所属と境界を保持する。安全を確認できない幅変更は適用しない。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop ProcessingWindow is open\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-remote-control",
      "name": "遠隔メッセージの必要幅",
      "diagramType": "sequenceDiagram",
      "purpose": "The A5 condition captions use natural identifier boundaries while retaining the width and arrowhead clearance required by remote messages. Both paper sizes preserve endpoints and text size without the earlier readability warning.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical ReservationService is ready\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\nP2->>P5: delivery reconciliation authorised\n"
    },
    {
      "id": "dev-seq-lane-self-control",
      "name": "自己メッセージを含む対照",
      "diagramType": "sequenceDiagram",
      "purpose": "Source-bound self calls retain their curve shape, marker direction, participant attachment and timing while condition captions gain space. A4 and A5 now preserve complete words without caption contacts; A5 text reaches approximately 9 pt. Fixed layout and explicit padding remain unchanged.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical ReservationService is ready\nP1->>P1: reserve\nP1->>P2: reserve\nP2-->>P1: result\noption ReconciliationService is ready\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-lane-japanese-control",
      "name": "日本語条件と活性区間の空き",
      "diagramType": "sequenceDiagram",
      "purpose": "日本語の条件名を活性区間から離し、文字の大きさを保ちながら読みやすい幅を確保する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical 予約処理を実行できる場合\nP1->>P2: reserve\nP2-->>P1: result\noption 確認結果に応じて再処理\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-nested-activation",
      "name": "入れ子の活性と条件枠の高さ",
      "diagramType": "sequenceDiagram",
      "purpose": "同じ参加者の二重の活性区間と、親子の条件枠の順序を保って、空白の高さを調整する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P1\nactivate P2\nloop OrderService is active\nP1->>P3: inspect\nP3-->>P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-par-branches",
      "name": "三つの並行区間の条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "並行区間の境界と処理の順序を保ちながら、条件名を活性区間から離して配置する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\npar HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\nand XMLParserReady is valid\nP1->>P3: inspect\nP3-->>P1: inspected\nand PaymentService is ready\nP1->>P4: authorize\nP4-->>P1: authorized\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-authored-blank",
      "name": "作者の空行を保つ高さ調整",
      "diagramType": "sequenceDiagram",
      "purpose": "作者が指定した条件名の改行と空行を一つの帯として保護し、その外側の余白を調整する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService<br/><br/>is active\nP1->>P3: inspect\nP3-->>P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-self-message",
      "name": "自己メッセージの形を保つ高さ調整",
      "diagramType": "sequenceDiagram",
      "purpose": "既知の自己メッセージを曲線・矢頭ごと移動し、A5本文の高さに収める。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\nP1->>P1: inspect\nP1-->>P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-recovery-japanese-punctuation",
      "name": "日本語のかぎ括弧と丸括弧を保つ条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "約物を含む日本語条件を、活性区間と条件枠から離して配置する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical 「予約済み」の注文を確認する\nP1->>P2: reserve\nP2-->>P1: result\noption 再処理（必要な場合）を実行する\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-recovery-japanese-mixed",
      "name": "英語識別子と日本語が混ざる条件名",
      "diagramType": "sequenceDiagram",
      "purpose": "英語識別子と日本語を併記した条件名で、文字欠落や不自然な分断を避ける。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical APIRequestReady を確認する\nP1->>P2: reserve\nP2-->>P1: result\noption HTTPResponse2 を再確認する\nP1->>P2: repair\nP2-->>P1: result\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-recovery-par-short",
      "name": "短い日本語条件を持つ三つの並行区間",
      "diagramType": "sequenceDiagram",
      "purpose": "短い日本語の条件でも中央の活性区間へ重ならない場所を探す。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 注文受付\nparticipant P2 as 在庫管理\nparticipant P3 as 決済処理\nparticipant P4 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\npar 注文を確認する\nP1->>P2: reserve\nP2-->>P1: reserved\nand 決済を確認する\nP1->>P3: authorize\nP3-->>P1: authorized\nand 配送を確認する\nP1->>P4: prepare\nP4-->>P1: prepared\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-self-markers",
      "name": "自己返信の終了印と非同期矢頭",
      "diagramType": "sequenceDiagram",
      "purpose": "自己メッセージの曲線・終了印・非同期矢頭を保ち、A5本文の高さに収める。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\nP1-xP1: inspect\nP1--)P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-authored-two-blanks",
      "name": "作者が指定した二つの空行",
      "diagramType": "sequenceDiagram",
      "purpose": "条件名に含まれる二つの空行を保護し、その外側の余白を詰める。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService<br/><br/><br/>is active\nP1->>P3: inspect\nP3-->>P1: inspected\ncritical HTTPRequestReady is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-height-authored-branches",
      "name": "内側の条件と分岐に作者行を持つ保持対照",
      "diagramType": "sequenceDiagram",
      "purpose": "A separate A5 candidate reserves measured space around the critical or loop keyword while preserving the selected physical text, complete conditions, source event order and authored rows. The prior candidate remains available; A4, fixed layout and explicit padding retain their established output.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService<br/><br/>is active\nP1->>P3: inspect\nP3-->>P1: inspected\ncritical HTTPRequestReady<br/><br/>is valid\nP1->>P2: reserve\nP2-->>P1: reserved\noption XMLParserReady<br/>is valid\nP1->>P2: repair\nP2-->>P1: repaired\nend\nP1->>P3: persist\nP3-->>P1: persisted\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-message-middle-active",
      "name": "中間の活性区間を横切るメッセージ",
      "diagramType": "sequenceDiagram",
      "purpose": "送受信者の間にある活性区間から、メッセージ文字だけを水平に離す。",
      "source": "sequenceDiagram\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nactivate P2\nP1->>P3: inspect\nP3-->>P1: inspected\nP1->>P3: persist\nP3-->>P1: persisted\ndeactivate P2\n"
    },
    {
      "id": "dev-seq-message-crossing-return",
      "name": "逆方向の返信と終了印・非同期矢頭",
      "diagramType": "sequenceDiagram",
      "purpose": "右から左へ戻る返信を含め、複数の途中参加者と活性区間を避けて文字を置く。",
      "source": "sequenceDiagram\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nactivate P2\nactivate P3\nP1->>P3: inspect\nP3-->>P1: inspected\nP2->>P4: authorize\nP4-->>P2: authorized\nP3-xP1: cancel\nP4--)P2: canceled\ndeactivate P3\ndeactivate P2\n"
    },
    {
      "id": "dev-seq-message-tight-control",
      "name": "横へ離す空き幅がない保持対照",
      "diagramType": "sequenceDiagram",
      "purpose": "途中の活性区間を避けるだけの幅がないメッセージは、原文や文字寸法を変えて無理に移動しない。",
      "source": "sequenceDiagram\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nactivate P2\nP1->>P3: InventoryTransactionReady\nP3-->>P1: InventoryTransactionResult\ndeactivate P2\n"
    },
    {
      "id": "dev-seq-self-active-short",
      "name": "活性区間の隣へ離す自己メッセージ",
      "diagramType": "sequenceDiagram",
      "purpose": "自己呼び出しと自己返信の文字を、同じ参加者の右側にある空き領域へ配置する。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\nP1->>P1: inspect\nP1-->>P1: inspected\nP1->>P2: reserve\nP2-->>P1: reserved\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-self-active-markers",
      "name": "終了印・非同期矢頭と条件の枝を保つ自己返信",
      "diagramType": "sequenceDiagram",
      "purpose": "自己返信の終了印と非同期矢頭を保ち、条件の枝ごとに同じ列内の空きへ文字を離す。",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\ncritical OrderService is ready\nP1-xP1: cancel\nP1--)P1: canceled\nP1->>P2: reserve\nP2-->>P1: reserved\noption RetryService is ready\nP1->>P1: retry\nP1-->>P1: retried\nP1->>P2: repair\nP2-->>P1: repaired\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    },
    {
      "id": "dev-seq-self-tight-control",
      "name": "自己メッセージの空き幅がない保持対照",
      "diagramType": "sequenceDiagram",
      "purpose": "Whole self-message identifiers gain a measured horizontal lane on A4 and A5. Participant order, event timing, arrowheads, activation ownership and frame membership remain intact while the standard-theme message contacts are cleared at the preceding physical type size.",
      "source": "sequenceDiagram\nparticipant P0 as 受付窓口\nparticipant P1 as 認証基盤\nparticipant P2 as 注文受付\nparticipant P3 as 在庫管理\nparticipant P4 as 決済処理\nparticipant P5 as 配送手配\nP0->>P1: check\nactivate P1\nactivate P2\nloop OrderService is active\nP1->>P1: InventoryTransactionReady\nP1-->>P1: InventoryTransactionResult\nP1->>P2: reserve\nP2-->>P1: reserved\nend\ndeactivate P2\ndeactivate P1\nP1-->>P0: complete\n"
    }
  ],
  "coverage": [
    {
      "id": "case-reading-shelf",
      "name": "開館前の書架確認",
      "source": "flowchart TD\n  subgraph shelf[\"開館準備\"]\n    direction TB\n    light[\"照明\"]\n    sign[\"案内札\"]\n    desk[\"返却台\"]\n  end\n"
    },
    {
      "id": "case-archive-handoff",
      "name": "資料を引き渡す",
      "source": "flowchart TD\n  subgraph desk[\"受付\"]\n    direction TB\n    take[\"資料を受領\"]\n    stamp[\"受領印\"]\n  end\n  subgraph vault[\"収蔵\"]\n    direction TB\n    mark[\"棚番号\"]\n    store[\"収蔵\"]\n  end\n  take --> stamp\n  stamp --> mark\n  mark --> store\n"
    },
    {
      "id": "case-ticket-paths",
      "name": "入場券の照合",
      "source": "flowchart TB\n  subgraph gate[\"入口\"]\n    direction TB\n    read[\"券を読む\"]\n    valid{\"有効？\"}\n    pass([\"入場\"])\n    check[\"窓口へ\"]\n    print(\"再発行\")\n  end\n  read --> valid\n  valid -->|はい| pass\n  valid -->|いいえ| check\n  check --> print\n"
    },
    {
      "id": "case-parallel-desks",
      "name": "返却と予約",
      "source": "flowchart TB\n  subgraph returns[\"返却係\"]\n    direction TB\n    take[\"受領\"]\n    shelve[\"戻す\"]\n  end\n  subgraph holds[\"予約係\"]\n    direction TB\n    query[\"照会\"]\n    notify[\"連絡\"]\n    hold[\"取置\"]\n  end\n  take --> shelve\n  query --> notify\n  notify --> hold\n"
    },
    {
      "id": "case-nested-ledger",
      "name": "収蔵庫の台帳",
      "source": "flowchart TB\n  subgraph outer[\"収蔵庫\"]\n    direction TB\n    subgraph inner[\"台帳係\"]\n      direction TB\n      scan[\"照合\"]\n      seal(\"封印\")\n    end\n  end\n  scan --> seal\n"
    },
    {
      "id": "case-three-envelopes",
      "name": "地域資料の保管",
      "source": "flowchart TB\n  subgraph town[\"地域資料\"]\n    direction TB\n    subgraph year[\"今年度\"]\n      direction TB\n      subgraph box[\"保存箱\"]\n        direction TB\n        card[\"目録札\"]\n      end\n    end\n  end\n"
    },
    {
      "id": "case-nested-outlet",
      "name": "工房から出荷する",
      "source": "flowchart TB\n  subgraph workshop[\"工房\"]\n    direction TB\n    subgraph rack[\"検品台\"]\n      direction TB\n      weigh[\"計量\"]\n      mark[\"検印\"]\n    end\n    pack[\"包装\"]\n  end\n  subgraph dispatch[\"発送\"]\n    direction TB\n    ship[\"発送\"]\n  end\n  weigh --> mark\n  mark --> pack\n  pack --> ship\n"
    },
    {
      "id": "case-outside-ledger",
      "name": "持出しを申請する",
      "source": "flowchart TB\n  subgraph lending[\"貸出係\"]\n    direction TB\n    read[\"確認\"]\n    lend[\"貸出\"]\n  end\n  start[\"申請\"]\n  exit[\"受取\"]\n  start --> read\n  read --> lend\n  lend --> exit\n"
    },
    {
      "id": "case-reverse-review",
      "name": "下から読む再点検票",
      "source": "flowchart BT\n  subgraph desk[\"再点検\"]\n    direction BT\n    open[\"受理\"]\n    verify[\"確認\"]\n    close[\"完了\"]\n  end\n  open --> verify\n  verify --> close\n"
    },
    {
      "id": "case-eastbound",
      "name": "左から読む出札",
      "source": "flowchart LR\n  subgraph gate[\"出札\"]\n    direction LR\n    buy[\"購入\"]\n    issue[\"発券\"]\n  end\n  subgraph train[\"乗車\"]\n    direction LR\n    board[\"乗車\"]\n  end\n  buy --> issue\n  issue --> board\n"
    },
    {
      "id": "case-westbound",
      "name": "右から読む返本",
      "source": "flowchart RL\n  subgraph ship[\"配送\"]\n    direction RL\n    box[\"梱包\"]\n    send[\"返送\"]\n  end\n  subgraph shop[\"店頭\"]\n    direction RL\n    read[\"受領\"]\n  end\n  box --> send\n  send --> read\n"
    },
    {
      "id": "case-mixed-directions",
      "name": "聞き取りと掲載",
      "source": "flowchart TB\n  subgraph listen[\"聞き取り\"]\n    direction RL\n    ask[\"質問\"]\n    note[\"記録\"]\n  end\n  subgraph edit[\"編集\"]\n    direction TB\n    type[\"入力\"]\n    show[\"掲載\"]\n  end\n  ask --> note\n  note --> type\n  type --> show\n"
    },
    {
      "id": "case-repair-loop",
      "name": "貸出機の再点検",
      "source": "flowchart TB\n  subgraph repair[\"点検室\"]\n    direction TB\n    fix[\"整備\"]\n    trial{\"作動？\"}\n    ship[\"引渡\"]\n  end\n  fix --> trial\n  trial -.->|再整備| fix\n  trial -->|正常| ship\n"
    },
    {
      "id": "case-checking-loop",
      "name": "標本の再観察",
      "source": "flowchart TB\n  subgraph lab[\"観察室\"]\n    direction TB\n    slide[\"標本\"]\n    lens((\"観察\"))\n    log[\"記録\"]\n  end\n  slide --> lens\n  lens -.->|再読| lens\n  lens --> log\n"
    },
    {
      "id": "case-loop-only",
      "name": "風向の巡回観測",
      "source": "flowchart TB\n  subgraph watch[\"巡回班\"]\n    direction TB\n    pole[\"風向\"]\n    time[\"時刻\"]\n    board[\"掲示\"]\n  end\n  pole --> time\n  time --> board\n  board -.->|次回| pole\n"
    },
    {
      "id": "case-two-way-handover",
      "name": "編集部と校閲部",
      "source": "flowchart TD\n  subgraph edit[\"編集\"]\n    direction TB\n    draft[\"起稿\"]\n    send[\"提出\"]\n  end\n  subgraph proof[\"校閲\"]\n    direction TB\n    check[\"照合\"]\n    pass[\"採用\"]\n  end\n  draft --> send\n  send --> check\n  check -.->|訂正| draft\n  check -->|確認済| pass\n"
    },
    {
      "id": "case-parallel-ink",
      "name": "契約案の照会",
      "source": "flowchart TB\n  subgraph office[\"照会\"]\n    direction TB\n    ask[\"照会元\"]\n    desk[\"窓口\"]\n    note[\"登録\"]\n  end\n  ask ==>|至急| desk\n  ask -.->|通常| desk\n  desk --> note\n"
    },
    {
      "id": "case-mark-ends",
      "name": "設備の端子表",
      "source": "flowchart TB\n  meter[\"計器\"]\n  plug[\"端子\"]\n  cab[\"配線\"]\n  rack[\"予備\"]\n  cover[\"外装\"]\n  meter <--> plug\n  plug o--o cab\n  cab x--x rack\n  rack --- cover\n"
    },
    {
      "id": "case-merge-inventory",
      "name": "三つの蔵書目録",
      "source": "flowchart TB\n  subgraph input[\"目録入力\"]\n    direction TB\n    donor[\"寄贈\"]\n    shop[\"購入\"]\n    swap[\"交換\"]\n  end\n  subgraph index[\"総目録\"]\n    direction TB\n    join[\"登録\"]\n    put[\"配架\"]\n  end\n  donor --> join\n  shop --> join\n  swap -.->|照合済| join\n  join --> put\n"
    },
    {
      "id": "case-bold-frames",
      "name": "印章の保管",
      "source": "flowchart TB\n  subgraph office[\"保管係\"]\n    direction TB\n    pick[\"受領\"]\n    seal[\"押印\"]\n    store[\"格納\"]\n  end\n  pick --> seal\n  seal --> store\n  style office stroke-width:4px\n  style store stroke-width:5px\n"
    },
    {
      "id": "case-shape-sort",
      "name": "返却物の仕分け",
      "source": "flowchart TB\n  start([\"受付\"])\n  sort{\"種別？\"}\n  book[\"本\"]\n  disc((\"盤\"))\n  store(\"保管\")\n  start --> sort\n  sort -->|図書| book\n  sort -->|音声| disc\n  book --> store\n  disc --> store\n"
    },
    {
      "id": "case-linebreak-notes",
      "name": "写真資料の整理",
      "source": "flowchart TB\n  subgraph archive[\"写真係\"]\n    direction TB\n    receive[\"写真を受領\"]\n    note[\"資料番号 A-17<br/>を台帳に記す\"]\n    verify[\"確認済みの写真を収蔵庫へ移す\"]\n  end\n  receive --> note\n  note -.->|撮影日の記載（年月日）がある場合| verify\n"
    },
    {
      "id": "case-unframed-chain",
      "name": "観測値を報告する",
      "source": "flowchart TB\n  read[\"計測\"]\n  log[\"記録\"]\n  report[\"報告\"]\n  read --> log\n  log --> report\n"
    },
    {
      "id": "case-asymmetric-room",
      "name": "閲覧室の振り分け",
      "source": "flowchart TB\n  subgraph desk[\"配架係\"]\n    direction TB\n    inbox[\"受取\"]\n    pick{\"分類\"}\n    fast[\"新刊\"]\n    check[\"年代を照合\"]\n    put[\"旧刊\"]\n    post[\"掲示\"]\n  end\n  inbox --> pick\n  pick -->|新| fast\n  pick -.->|既刊| check\n  check --> put\n  fast --> post\n  put --> post\n"
    },
    {
      "id": "case-siblings-at-exit",
      "name": "製本と受渡し",
      "source": "flowchart TB\n  subgraph atelier[\"作業場\"]\n    direction TB\n    subgraph bind[\"製本係\"]\n      direction TB\n      glue[\"糊付け\"]\n      dry[\"乾燥\"]\n      bindup[\"製本\"]\n    end\n    subgraph stock[\"在庫係\"]\n      direction TB\n      pack[\"梱包\"]\n    end\n  end\n  glue --> dry\n  dry --> bindup\n"
    },
    {
      "id": "case-railed-chain",
      "name": "収蔵箱の受渡し",
      "source": "flowchart TB\n  subgraph cab[\"保管\"]\n    direction TB\n    check[\"点検\"]\n    hold[\"仮置\"]\n    lock[\"施錠\"]\n  end\n  check ---> hold\n  hold ==> lock\n"
    },
    {
      "id": "case-wide-terminal-rule",
      "name": "太罫の確定欄",
      "source": "flowchart TB\n  take[\"受け付ける\"]\n  close[\"確定する\"]\n  take --> close\n  style close stroke-width:16px\n"
    },
    {
      "id": "case-mixed-type-siblings",
      "name": "原本と写しを登録する",
      "source": "flowchart TB\n  subgraph archive[\"資料室\"]\n    direction TB\n    subgraph shelf[\"整理台\"]\n      direction TB\n      original[\"原本\"]\n      duplicate[\"写し\"]\n    end\n    finish[\"登録\"]\n  end\n  original --> finish\n  duplicate --> finish\n  style original font-size:12px\n  style duplicate font-size:30px\n  style finish font-size:12px\n"
    },
    {
      "id": "case-large-type-handoff",
      "name": "決裁欄を経て原本を保管する",
      "source": "flowchart TB\n  subgraph counter[\"受付\"]\n    direction TB\n    open[\"申請を受ける\"]\n    sign[\"決裁\"]\n  end\n  subgraph vault[\"保管\"]\n    direction TB\n    store[\"原本を収める\"]\n  end\n  open --> sign\n  sign --> store\n  style sign font-size:30px\n"
    },
    {
      "id": "case-museum-seal-review",
      "name": "所蔵印の照合",
      "source": "flowchart TD\n  subgraph accept[\"寄託を受ける\"]\n    direction TB\n    receive[\"台帳を開く\"]\n    match{\"印は合う？\"}\n  end\n  subgraph file[\"目録\"]\n    direction TB\n    register[\"登録する\"]\n    shelve[\"収蔵する\"]\n  end\n  receive --> match\n  match -->|旧台帳の「所蔵印」（昭和四十年度受入分）と現物を照合できた場合に限る。| register\n  match -.->|資料名には一致するが、押印位置・文字の向きが異なる場合は再点検| shelve\n  register --> shelve\n"
    },
    {
      "id": "case-traveling-exhibition",
      "name": "巡回写真展の貸出",
      "source": "flowchart TD\n  p01[\"貸出依頼を受ける\"]\n  p02[\"会場名を確認する\"]\n  p03[\"展示期間を照合する\"]\n  p04[\"候補作を選ぶ\"]\n  p05[\"貸出条件を確認する\"]\n  p06[\"使用許可を取る\"]\n  p07[\"展示順を決める\"]\n  p08[\"額装を点検する\"]\n  p09[\"状態を撮影する\"]\n  p10[\"縁を養生する\"]\n  p11[\"梱包票を付ける\"]\n  p12[\"輸送箱を封じる\"]\n  p13[\"受領者に引き渡す\"]\n  p14[\"会場で開梱する\"]\n  p15[\"設置位置を測る\"]\n  p16[\"パネルを掛ける\"]\n  p17[\"照明を調整する\"]\n  p18[\"開場前に点検する\"]\n  p19[\"閉幕後に取り外す\"]\n  p20[\"返送時に照合する\"]\n  p21[\"収蔵庫へ戻す\"]\n  p22[\"貸出台帳を閉じる\"]\n  p01 --> p02\n  p02 --> p03\n  p03 --> p04\n  p04 --> p05\n  p05 --> p06\n  p06 --> p07\n  p07 --> p08\n  p08 --> p09\n  p09 --> p10\n  p10 --> p11\n  p11 --> p12\n  p12 --> p13\n  p13 --> p14\n  p14 --> p15\n  p15 --> p16\n  p16 --> p17\n  p17 --> p18\n  p18 --> p19\n  p19 --> p20\n  p20 --> p21\n  p21 --> p22\n"
    },
    {
      "id": "case-full-accession",
      "name": "資料受入れの全工程",
      "source": "flowchart TB\n  s00[\"搬入\"]\n  s01[\"受領\"]\n  s02[\"開梱\"]\n  s03[\"点数確認\"]\n  s04[\"仮番号付与\"]\n  s05[\"依頼状確認\"]\n  s06[\"管理者登録\"]\n  s07[\"由来記録\"]\n  s08[\"寸法測定\"]\n  s09[\"重量測定\"]\n  s10[\"材質確認\"]\n  s11[\"破損点検\"]\n  s12[\"状態記録\"]\n  s13[\"表面撮影\"]\n  s14[\"背面撮影\"]\n  s15[\"側面撮影\"]\n  s16[\"写真整理\"]\n  s17[\"色調確認\"]\n  s18[\"管理札作成\"]\n  s19[\"管理札取付\"]\n  s20[\"包装材選定\"]\n  s21[\"中性紙裁断\"]\n  s22[\"緩衝材設置\"]\n  s23[\"内箱固定\"]\n  s24[\"箱番号付与\"]\n  s25[\"箱ラベル貼付\"]\n  s26[\"収蔵棚選定\"]\n  s27[\"段番号確認\"]\n  s28[\"収架\"]\n  s29[\"位置記録\"]\n  s30[\"台帳照合\"]\n  s31[\"照合印押印\"]\n  s32[\"報告書作成\"]\n  s33[\"受領書発行\"]\n  s34[\"控え保管\"]\n  s35[\"完了通知\"]\n  s00 --> s01\n  s01 --> s02\n  s02 --> s03\n  s03 --> s04\n  s04 --> s05\n  s05 --> s06\n  s06 --> s07\n  s07 --> s08\n  s08 --> s09\n  s09 --> s10\n  s10 --> s11\n  s11 --> s12\n  s12 --> s13\n  s13 --> s14\n  s14 --> s15\n  s15 --> s16\n  s16 --> s17\n  s17 --> s18\n  s18 --> s19\n  s19 --> s20\n  s20 --> s21\n  s21 --> s22\n  s22 --> s23\n  s23 --> s24\n  s24 --> s25\n  s25 --> s26\n  s26 --> s27\n  s27 --> s28\n  s28 --> s29\n  s29 --> s30\n  s30 --> s31\n  s31 --> s32\n  s32 --> s33\n  s33 --> s34\n  s34 --> s35\n"
    },
    {
      "id": "case-sequence-transfer",
      "name": "引き渡しの時系列",
      "source": "sequenceDiagram\n  participant A as 受付\n  participant B as 記録係\n  A->>B: 資料を渡す\n  B-->>A: 受領番号\n"
    },
    {
      "id": "case-state-checkout",
      "name": "備品の貸出状態",
      "source": "stateDiagram-v2\n  [*] --> 保管中\n  保管中 --> 貸出中 : 出庫\n  貸出中 --> 保管中 : 返却\n"
    },
    {
      "id": "case-gantt-exhibit",
      "name": "展示替えの日程",
      "source": "gantt\n  title 展示替え\n  dateFormat YYYY-MM-DD\n  section 準備\n  箱詰め :a, 2025-04-01, 1d\n  展示 :after a, 2d\n"
    },
    {
      "id": "case-group-endpoint",
      "name": "部門そのものへの接続",
      "source": "flowchart TB\n  desk[\"窓口\"]\n  subgraph vault[\"収蔵庫\"]\n    shelf[\"棚\"]\n  end\n  desk --> vault\n"
    },
    {
      "id": "case-cylinder-store",
      "name": "台帳データベース",
      "source": "flowchart TB\n  form[\"受付票\"] --> ledger[(\"台帳\")]\n"
    },
    {
      "id": "case-unfinished-label",
      "name": "閉じ忘れた工程名",
      "source": "flowchart TD\n  a[\"受付\"] --> b[\"目録\n"
    }
  ],
  "external": {
    "schemaVersion": 1,
    "id": "shiokaze",
    "version": "1.0.0",
    "fonts": {
      "node": [
        "Noto Sans CJK JP",
        "Hiragino Sans",
        "Yu Gothic"
      ],
      "edge": [
        "Noto Sans CJK JP",
        "Hiragino Sans",
        "Yu Gothic"
      ],
      "group": [
        "Noto Serif CJK JP",
        "Hiragino Mincho ProN",
        "Yu Mincho"
      ]
    },
    "sizes": {
      "nodePt": 9,
      "groupPt": 9.5,
      "rulePt": 0.65
    },
    "colors": {
      "paper": "#ffffff",
      "ink": "#193e46",
      "rule": "#285560",
      "band": "#dbe9e8",
      "accent": "#176571"
    },
    "groupHeader": "band",
    "requiredProperties": [
      "colors.ink",
      "colors.rule"
    ]
  },
  "diagramNames": {
    "flowchart": "フローチャート",
    "sequenceDiagram": "シーケンス図",
    "classDiagram": "クラス図",
    "stateDiagram-v2": "状態図",
    "erDiagram": "ER図",
    "architecture-beta": "配置構成図",
    "C4Context": "C4コンテキスト図",
    "C4Container": "C4コンテナ図",
    "C4Component": "C4コンポーネント図",
    "C4Dynamic": "C4動的モデル",
    "C4Deployment": "C4デプロイメント図",
    "gitGraph": "Gitグラフ",
    "gantt": "ガントチャート",
    "timeline": "タイムライン",
    "pie": "円グラフ",
    "journey": "ユーザージャーニー",
    "mindmap": "マインドマップ",
    "requirementDiagram": "要求図",
    "quadrantChart": "四象限図",
    "block-beta": "ブロック図",
    "xychart-beta": "XYチャート",
    "sankey-beta": "サンキー図",
    "packet-beta": "パケット図",
    "kanban": "カンバン",
    "radar-beta": "レーダーチャート",
    "treemap-beta": "ツリーマップ"
  }
};
