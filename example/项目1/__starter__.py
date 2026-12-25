from importlib import import_module

from __runtime__ import Global, runtime


# 项目级配置 ---------------------------------------------------------------
screen_names = ["屏幕1"]
actors = ["角色1", "角色2"]
actor_screens = {
    "角色1": 0,
    "角色2": 0,
}

# 公共变量。用 dict 时可以直接给默认值；也仍然支持 ["变量1", "变量2"]。
globe = Global(vars={
    "变量1": 0,
    "变量2": 0,
})
runtime.set_global(globe)

# 必须先创建角色，再导入角色脚本：角色脚本顶部的 getSelf(...) 才能成功。
for actor_name in actors:
    runtime.create_actor(actor_name, screen=actor_screens[actor_name])


def load_actor_scripts() -> None:
    for actor_name in actors:
        import_module(actor_name)


def main() -> None:
    load_actor_scripts()
    runtime.run_forever(auto_stop_when_idle=True)


if __name__ == "__main__":
    main()
