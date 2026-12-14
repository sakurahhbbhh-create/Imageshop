"""The left tool panel is defined here. Custom actions use App.tool_<action>."""
from operations import TRANSFORMS

TOOLS = {
    "基础处理": {"裁切":"crop", **{name:"transform" for name in TRANSFORMS},
               "调整尺寸":"resize", "图片压缩":"compress", "马赛克":"mosaic"},
    "证件照处理": {"更换底色":"background", "证件照尺寸":"presets",
                "自定义尺寸":"custom_id", "打印排版":"sheet"},
    "抠图": {"取色去底":"pick", "框选主体":"frame", "擦除":"erase",
           "恢复画笔":"repair", "边缘柔化":"soften", "裁去透明边":"trim"},
    "调色美化": {"手动调色":"tune", "自动对比":"auto", "黑白":"mono",
               "暖调":"warm", "冷调":"cool", "怀旧":"sepia"},
}
TAB_ICONS = {"基础处理":"crop","证件照处理":"id","抠图":"cut","调色美化":"tune"}
TRANSFORM_ICONS = {"左转 90°":"left","右转 90°":"right","水平镜像":"mirror","垂直镜像":"flip"}
PALETTES = {
    "基础处理": ("blue","sky","sky","teal","teal","violet","orange","rose"),
    "证件照处理": ("rose","blue","teal","violet"),
    "抠图": ("blue","teal","rose","sky","violet","orange"),
    "调色美化": ("blue","violet","teal","orange","sky","amber"),
}

