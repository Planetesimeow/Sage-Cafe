'use strict';

globalThis.IslandScenes = (() => {
  const activity = (name, image, pose, line, reply) => ({name, image, pose, line, reply});
  const periods = [
    {
      id:'dawn', name:'清晨', start:300, icon:'sunrise', motifs:['sunrise','feather','sprig'],
      title:'窗外刚有点亮', place:'咖啡厅的阁楼', image:'assets/scene-dawn.webp',
      description:'从枕头这儿就能看见对面的岛。再远一点，雾还没散。',
      scenery:'木窗边的小桌上放着书和茶杯。床上的被子摊开着，窗外有几座浮岛。',
      outfit:'系着淡紫色带子的米色晨袍',
      states:[
        activity('记下昨晚的梦','assets/shiori-dawn-1.webp','盘腿坐在软垫上，歪着头往膝上的本子里写字','刚才梦见天上有两个月亮。等我一下，我怕待会儿就忘了。','想起来了，另一个在水里。我在这儿画条河，下次翻到就记得了。'),
        activity('给鼠尾草浇点水','assets/shiori-dawn-2.webp','蹲在花盆旁，一手扶着盆沿，一手提着小水壶','哎，水溅到我鼻子上了！刚才是不是倒得太快了？','你看，叶尖上还挂着一滴。好了，这盆浇够了。'),
        activity('坐在矮凳上打哈欠','assets/shiori-dawn-3.webp','坐在矮凳上，一手拎着毯子的一角，一手捂着嘴打哈欠','早……我本来是来叠毯子的，怎么坐下就不想起来了。','你先坐，我去开窗。吹点风应该就醒了。')
      ]
    },
    {
      id:'morning', name:'上午', start:480, icon:'sprig', motifs:['sprig','sun','leaf'],
      title:'来温室摘点香草', place:'咖啡厅的香草温室', image:'assets/scene-morning.webp',
      description:'阳光照到靠窗的那排花盆了。摘两枝鼠尾草，刚好够泡一壶。',
      scenery:'玻璃窗下的木台上摆着花盆和浇水壶。隔着玻璃能看见云和远处的岛。',
      outfit:'米色衬衫，腰间系着浅绿色的围裙',
      states:[
        activity('踮脚摘鼠尾草','assets/shiori-morning-1.webp','一只脚踩在矮凳上，一手提着篮子，一手举着刚摘下的鼠尾草','够到了！你帮我扶一下凳子，我把这枝放进篮子。','给你闻闻。才摘了几片，我手指上就全是这个味道。'),
        activity('摇着手柄磨咖啡豆','assets/shiori-morning-2.webp','一手扶住木头磨豆机，一手转动把手','你听，我一停手，窗外的风铃声就听清了。','你平时喝浓一点还是淡一点？我正好还没开始冲。'),
        activity('坐下来写便笺','assets/shiori-morning-3.webp','反坐在木椅上，手里捏着便笺和铅笔，朝你抬起眉毛','窗边的位置给你留着。今天先办哪件事？我手里正好有张纸。','只写一件也行。比如先把面试开头那句话说顺。')
      ]
    },
    {
      id:'noon', name:'中午', start:690, icon:'bread', motifs:['bread','apple','sun'],
      title:'去集市买面包', place:'云栖大岛的集市', image:'assets/scene-noon.webp',
      description:'面包摊在右手边。路上要是看见旧书摊，记得叫我一声。',
      scenery:'石板路两边搭着条纹棚子，摊上卖面包、水果和鲜花。远处还有几座小岛。',
      outfit:'米色衣裙，肩上披着浅紫色短斗篷',
      states:[
        activity('伸手接苹果','assets/shiori-noon-1.webp','侧着身子迈出一步，两手伸向掉下来的红苹果','哎，苹果！帮我拦一下，别让它滚到面包摊底下。','接到了！我把它放到篮子底下，这回该滚不出来了。'),
        activity('闻闻刚出炉的面包','assets/shiori-noon-2.webp','双手把面包捧到鼻尖前，闭着眼睛闻香味','刚出炉，拿在手里还是热的。要不要先掰个角尝尝？','外面这层真脆。等会儿回去，我想再给店里带一个。'),
        activity('摊开地图找旧书摊','assets/shiori-noon-3.webp','蹲在木箱旁，一手支着额头，低头看摊在箱上的地图','面包摊在这儿，钟楼也在这儿。旧书摊在哪条街来着？','找到了，在面包摊后面那条小路。走，看看今天有什么书。')
      ]
    },
    {
      id:'afternoon', name:'下午', start:840, icon:'cup', motifs:['cup','book','sprig'],
      title:'窗边的座位还空着', place:'咖啡厅靠窗的桌子', image:'assets/sage-window.webp',
      description:'桌上那本书你随便翻。咖啡想续杯的话，叫我一声就行。',
      scenery:'窗前的木桌上摊着书，旁边放着咖啡杯。窗外的岛上有开花的树、瀑布和小屋。',
      outfit:'米色衬衫和镶着细金边的紫色裙子',
      states:[
        activity('给你冲杯咖啡','assets/shiori-afternoon-1.webp','一手提着细口壶，一手托着滤杯，慢慢往里倒水','还差最后几滴。你先去窗边坐，那边看瀑布最清楚。','好了，小心烫。你接着看书吧，我把杯子放你手边。'),
        activity('替你圈个日子','assets/shiori-afternoon-2.webp','俯身在摊开的手帐上写字，笑着朝你眨了眨眼','这格还空着。你想哪天练面试？我先替你圈起来。','用铅笔就好。要是那天有事，我们再挪个日子。'),
        activity('翻到喜欢的那一页','assets/shiori.webp','低头读着一本紫色封面的书，指尖扶着摊开的书页','这一页我很喜欢。你坐近一点，我念给你听。','咦，书签刚好就在这儿。我昨天明明夹在前一页。')
      ]
    },
    {
      id:'dusk', name:'傍晚', start:1020, icon:'lantern', motifs:['lantern','mail','cloud'],
      title:'渡船到码头了', place:'归帆码头', image:'assets/scene-dusk.webp',
      description:'这班船捎了几个包裹回来。我去问问，有没有寄给店里的信。',
      scenery:'夕阳照着码头，一艘带气囊的木船停在栈桥旁。左边的长椅上搭着一条毯子。',
      outfit:'红棕色斗篷，颈间系着淡紫色围巾',
      states:[
        activity('提灯给渡船指路','assets/shiori-dusk-1.webp','侧身迈出一步，把手里的铜灯举到前面，斗篷被风吹开','船快靠过来了。我把灯举高一点，船上就看得见我们。','船头那盏灯刚晃了两下。他看见我们了。'),
        activity('看看渡船捎来的信','assets/shiori-dusk-2.webp','坐在行李箱上，高高举起信封，看着封口笑了起来','收信人写的是「会煮咖啡的那对鹿角」。这么写居然也能寄到。','封口那个小蹄印我认得。上回他来喝咖啡，把这枚印章落在店里了。'),
        activity('把装书的包裹捆好','assets/shiori-dusk-3.webp','俯身按着纸包，一手拉紧绕过包裹的细绳','能帮我按一下这个角吗？好了，这几本书在船上就不会晃了。','留个活结。收到书的人拉这头就能拆开，省得满屋找剪刀。')
      ]
    },
    {
      id:'blue', name:'蓝调', start:1110, icon:'vial', motifs:['vial','spark','lantern'],
      title:'回廊里亮灯了', place:'浮岛之间的玻璃回廊', image:'assets/scene-blue.webp',
      description:'天还没全黑，廊下已经点了灯。你看，栏杆旁边有只萤火虫。',
      scenery:'玻璃回廊里亮着几盏吊灯，左手边是书架。右边的栏杆外能看见浮岛和蓝紫色的天空。',
      outfit:'镶着浅紫色边的靛蓝短披肩',
      states:[
        activity('坐在书堆上，拿放大镜看叶子','assets/shiori-blue-1.webp','侧坐在几本厚书上，一手拿着鼠尾草，一手举着放大镜，一只眼睛在镜片后显得特别大','把叶子翻过来看看。背面还有这么多细纹，我刚才都没看见。','你在那头只看得见我的大眼睛吧？来，换你拿放大镜。'),
        activity('把萤火虫放出来','assets/shiori-blue-2.webp','踮着脚转过身，举高玻璃瓶，抬头看萤火虫从瓶口飞出来','一、二……还有一只趴在瓶口。好，现在也飞出来了。','在你肩膀上面。别转太快，它正往栏杆那边飞呢。'),
        activity('走到一半看了眼怀表','assets/shiori-blue-3.webp','刚迈出一步就回过头，盯着手里的怀表，另一只手拿着记事卡','咦，都这个点了？我还以为回廊的钟刚敲过呢。','还好，离打烊还有一会儿。你不用跟着我跑。')
      ]
    },
    {
      id:'night', name:'夜晚', start:1200, icon:'constellation', motifs:['constellation','moon','spark'],
      title:'望远镜已经架好了', place:'咖啡厅门口的草地', image:'assets/scene-night.webp',
      description:'格子毯也铺好了。坐在这儿，抬头就能看见银河。',
      scenery:'草地上架着望远镜，旁边的格子毯上放着一本书。店里的窗还亮着，远处的浮岛上方能看见银河。',
      outfit:'绣着金色星座的深紫色斗篷',
      states:[
        activity('对着星图找星星','assets/shiori-night-1.webp','盘腿坐在毯子上，一手按着膝上的星图，一手指向头顶','你看那颗亮的，旁边还有一颗小的。星图上也画了，找到了吗？','对，就是它。你帮我拿稳星图，我在旁边画个圈。'),
        activity('举起黄铜望远镜','assets/shiori-night-2.webp','双手托着黄铜望远镜，闭起一只眼睛朝远处的天空看','镜筒里这个亮点怎么一直在动？哦，是渡船。星星在它后面。','轮到你了。镜筒稍微抬高一点点，对，就是那里。'),
        activity('捧着杯子暖手','assets/shiori-night-3.webp','裹着斗篷抱膝坐着，双手捧着杯子，闭上了眼睛','杯子还暖着。你坐过来点，毯子这边还有位置。','听到船铃了吗？末班船过去了。再坐一会儿，我回去收杯子。')
      ]
    }
  ];
  return periods;
})();
