'use strict';

// Original practice items for the café chalkboard. IDs also identify unfinished attempts.
window.ChalkboardQuestions = [
  {
    id:'eju-notebooks', track:'EJU', topic:'数学', lang:'ja',
    stem:'ノートは1冊240円、鉛筆は1本80円です。合わせて7個買って1,200円払いました。ノートは何冊ですか。',
    choices:['2冊','3冊','4冊','5冊'], answer:2,
    explanation:'先把七件都当成铅笔，就是 560 円。每换成一本笔记本，多付 160 円。差额 640 円，正好能换四本。'
  },
  {
    id:'eju-parabola', track:'EJU', topic:'数学', lang:'ja',
    stem:'関数 y = x² − 6x + 11 の最小値はいくつですか。',
    choices:['2','3','5','11'], answer:0,
    explanation:'配方后是 y = (x − 3)² + 2。平方项最小是零，所以 x 等于 3 时，y 的最小值是 2。'
  },
  {
    id:'eju-demand', track:'EJU', topic:'综合科目', lang:'ja',
    stem:'右上がりの供給曲線は変わらず、右下がりの需要曲線だけが右に移動しました。新しい均衡ではどうなりますか。',
    choices:['価格は下がり、取引量は減る','価格は上がり、取引量は減る','価格は下がり、取引量は増える','価格は上がり、取引量は増える'], answer:3,
    explanation:'把新的需求曲线画在原曲线右边。它和同一条供给曲线的交点更高、也更靠右，价格与成交量都会上升。'
  },
  {
    id:'eju-book-return', track:'EJU', topic:'日本语阅读', lang:'ja',
    passage:'返却ポストは工事のため金曜日まで使えません。工事中に返却期限を迎える本は、翌週の月曜日まで窓口で受け付けます。',
    stem:'木曜日が返却期限の本は、どうすればよいですか。',
    choices:['金曜日にポストへ入れる','翌週の月曜日までに窓口へ持っていく','月曜日の後でポストへ入れる','工事が終わる前に郵送する'], answer:1,
    explanation:'周四属于施工期间。通知把这批书的期限延到下周一，归还地点写的是「窓口」，也就是柜台。'
  },
  {
    id:'n1-without', track:'N1', topic:'语法', lang:'ja',
    stem:'地域の皆さんのご協力（　）、今回の古書市を無事に開くことはできませんでした。',
    choices:['を皮切りに','に即して','なくしては','のかたわら'], answer:2,
    explanation:'「名词＋なくしては」表示缺了这个条件，事情就办不成。店主是在感谢大家，意思是少了大家的帮助，旧书市集就办不起来。'
  },
  {
    id:'n1-gist', track:'N1', topic:'词汇', lang:'ja',
    passage:'店主は、初めて来た客にも分かるように、この島の歴史をかいつまんで話した。',
    stem:'ここでの「かいつまんで」に最も近い意味はどれですか。',
    choices:['順番を逆にして','細かい部分を省いて','声をひそめて','一字一句繰り返して'], answer:1,
    explanation:'「かいつまんで話す」就是挑要点来讲。所以选「細かい部分を省いて」，省去细节。'
  },
  {
    id:'toefl-lending', track:'TOEFL', topic:'阅读', lang:'en',
    passage:'The reading room will stay open an hour later this week. The lending desk, however, will close at its usual time.',
    stem:'What can students do during the extra hour?',
    choices:['Borrow a book at the desk','Ask a librarian to renew a loan','Collect a reserved book at the desk','Read in the reading room'], answer:3,
    explanation:'留意 however 后面的那句。延长开放的是阅览室，借书柜台仍按平时的时间关闭。'
  },
  {
    id:'toefl-seedlings', track:'TOEFL', topic:'阅读', lang:'en',
    passage:'Two trays of seeds received the same amount of light and water. The seeds in the warmer tray sprouted three days earlier.',
    stem:'Which condition differed between the two trays?',
    choices:['Temperature','Amount of light','Amount of water','Size of the trays'], answer:0,
    explanation:'第一句排除了光照和水量。第二句的 warmer 指出两盘种子处在不同温度，提前发芽是观察结果。'
  }
];
