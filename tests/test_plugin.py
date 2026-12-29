"""Offline behavior checks. AstrBot/HTTP are mocked; these are not adapter tests."""
import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch


ROOT = Path(__file__).resolve().parents[1]


class At:
    def __init__(self, qq):
        self.qq = qq


class Plain:
    def __init__(self, text):
        self.text = text


def reply_text(reply):
    return reply if isinstance(reply, str) else "".join(part.text for part in reply if isinstance(part, Plain))


def load_plugin():
    def decorator(*args, **kwargs):
        return lambda target: target

    class Star:
        def __init__(self, context):
            self.context = context

    modules = {
        name: types.ModuleType(name)
        for name in ("astrbot", "astrbot.api", "astrbot.api.event", "astrbot.api.message_components", "astrbot.api.star", "aiohttp")
    }
    modules["astrbot.api"].AstrBotConfig = dict
    modules["astrbot.api.event"].AstrMessageEvent = object
    modules["astrbot.api.message_components"].At = At
    modules["astrbot.api.message_components"].Plain = Plain
    modules["astrbot.api.event"].filter = types.SimpleNamespace(
        on_astrbot_loaded=decorator, event_message_type=decorator,
        EventMessageType=types.SimpleNamespace(ALL="all"),
    )
    modules["astrbot.api.star"].Context = object
    modules["astrbot.api.star"].Star = Star
    modules["astrbot.api.star"].StarTools = types.SimpleNamespace()
    modules["astrbot.api.star"].register = decorator
    previous = {name: sys.modules.get(name) for name in modules}
    sys.modules.update(modules)
    try:
        spec = importlib.util.spec_from_file_location("leo_main", ROOT / "main.py")
        plugin_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(plugin_module)
        return plugin_module, modules["astrbot.api.star"].StarTools
    finally:
        for name, value in previous.items():
            if value is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = value


MAIN, STAR_TOOLS = load_plugin()


class Event:
    def __init__(self, uid="10", admin=False, private=False, text=""):
        self.uid = uid
        self.allowed = admin
        self.private = private
        self.message_str = text
        self.unified_msg_origin = "test-origin"
        self.message_obj = types.SimpleNamespace(raw_message={}, message_id="1")
        self.stopped = False

    def get_sender_id(self):
        return self.uid

    def get_platform_name(self):
        return "aiocqhttp"

    def get_self_id(self):
        return "99"

    def get_group_id(self):
        return "" if self.private else "20"

    def is_admin(self):
        return self.allowed

    def get_messages(self):
        return []

    def stop_event(self):
        self.stopped = True

    def plain_result(self, text):
        return text

    def chain_result(self, chain):
        return chain


class PluginTests(unittest.IsolatedAsyncioTestCase):
    async def test_community_routes_obey_maintenance_takeover_and_workbench_toggle(self):
        self.config['spam_limit'] = 1000
        reply, consumed = await self.run_command('/社区课程创建 课程|说明|2', admin=True)
        self.assertTrue(consumed)
        group = self.plugin.group(self.key)
        ident = next(iter(group['community']['社区课程']))
        await self.run_command('/社区课程发布 ' + ident, admin=True)
        group['maintenance'] = MAIN.time.time() + 100
        self.assertIn('维护', (await self.run_command('/社区课程报名 ' + ident))[0])
        self.assertFalse(group['community']['社区课程'][ident]['people'])
        group['maintenance'] = 0
        await self.run_command('关闭 扩展工作台', admin=True)
        self.assertIn('关闭', (await self.run_command('/社区课程报名 ' + ident))[0])
        await self.run_command('开启 扩展工作台', admin=True)
        self.assertIn('完成', (await self.run_command('/社区课程报名 ' + ident))[0])
        self.config['takeover_only'] = True
        self.assertEqual(await self.run_command('/社区课程退报 ' + ident), (None, False))

    async def test_community_web_operations_keep_answers_in_admin_results(self):
        self.config['dashboard_users'] = ['operator']
        group = self.plugin.group(self.key)
        await self.plugin.dashboard_operate({'group': self.key, 'op': 'workbench', 'command': '安全问答创建',
                                             'argument': '安全测验|说明|2'}, 'operator')
        ident = next(iter(group['community']['安全问答']))
        await self.plugin.dashboard_operate({'group': self.key, 'op': 'workbench', 'command': '安全问答加题',
                                             'argument': ident + '|问题|ANSWER-FIXTURE-ONLY|提示'}, 'operator')
        self.assertNotIn('ANSWER-FIXTURE-ONLY', json.dumps(self.plugin.dashboard_snapshot()))
        self.assertNotIn('ANSWER-FIXTURE-ONLY', json.dumps(MAIN.CATALOG))
        self.assertEqual(group['workbench']['audit'][-1]['actor'], 'web:operator')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT)
        STAR_TOOLS.get_data_dir = lambda name: Path(self.tmp.name)
        self.config = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
        self.config = {name: spec["default"] for name, spec in self.config.items()}
        self.plugin = MAIN.LeoCustom(types.SimpleNamespace(), self.config)
        self.plugin.action = AsyncMock(return_value=True)
        self.plugin.send = AsyncMock()
        self.key = "aiocqhttp:99:20"

    def tearDown(self):
        self.tmp.cleanup()

    async def run_command(self, text, admin=False, private=False):
        event = Event(admin=admin, private=private)
        return await self.plugin.handle(event, self.key, event.uid, text, private)

    async def test_admin_action_denied_to_member(self):
        reply, consumed = await self.run_command("踢 42")
        self.assertTrue(consumed)
        self.assertIn("管理员", reply)
        self.plugin.action.assert_not_called()

    async def test_onebot_role_does_not_grant_other_platform_permissions(self):
        event = Event()
        event.message_obj.raw_message = {"sender": {"role": "admin"}}
        self.assertTrue(self.plugin.admin(event))
        event.get_platform_name = lambda: "other"
        self.assertFalse(self.plugin.admin(event))
        reply, consumed = await self.plugin.handle(event, self.key, event.uid, "/公告清除", False)
        self.assertTrue(consumed)
        self.assertIn("管理员权限", reply)
        event.get_platform_name = lambda: "aiocqhttp"
        event.message_obj.raw_message = {"sender": None}
        self.assertFalse(self.plugin.admin(event))

    async def test_invalid_admin_command_and_reload_return_specific_errors(self):
        self.assertIn("用法", (await self.run_command("禁", admin=True))[0])
        self.assertIn("用法", (await self.run_command("禁 42", admin=True))[0])
        self.plugin.action.assert_not_called()
        event = Event(admin=True)
        event.get_messages = lambda: [type("At", (), {"qq": "42"})()]
        self.assertIn("操作完成", (await self.plugin.handle(event, self.key, event.uid, "禁 42", False))[0])
        self.plugin.action.assert_awaited_once_with(event, "mute", "42", 42)
        self.assertIn("用法", (await self.run_command("/维护 错误", admin=True))[0])
        self.assertIn("用法", (await self.run_command("/跳过验证", admin=True))[0])
        self.config["timezone_offset"] = 99
        self.assertIn("维护开始", (await self.run_command("/维护 2099-01-01T03:00:00", admin=True))[0])
        config_path = Path(self.tmp.name) / "config.json"
        config_path.write_text("{", encoding="utf-8")
        config = type("测试设置", (dict,), {})(self.config)
        config.config_path = config_path
        self.plugin.config = config
        reply, consumed = await self.run_command("/重载设置", admin=True)
        self.assertTrue(consumed)
        self.assertIn("设置档读取失败", reply)
        self.assertEqual(config["spam_limit"], self.config["spam_limit"])

    async def test_checkin_at_most_once_per_day_and_persists(self):
        await self.run_command("/签到")
        await self.run_command("/签到")
        self.plugin.save()
        other = MAIN.LeoCustom(types.SimpleNamespace(), self.config)
        self.assertEqual(other.group(self.key)["members"]["10"]["points"], 10)

    async def test_ads_limit_is_enforced(self):
        self.config.update(ad_daily_limit=1, ad_cooldown=0)
        await self.run_command("/宣传白名单 新增 10", admin=True)
        _, consumed = await self.run_command("https://example.com")
        self.assertFalse(consumed)
        reply, consumed = await self.run_command("https://example.com")
        self.assertTrue(consumed)
        self.assertIn("额度", reply_text(reply))

    async def test_cooperation_mention_alias_and_takeover(self):
        self.config["spam_limit"] = 1000
        for command in ("/合作", "合作", "@Leo studio-全能型机器人 /合作", "<@99> / 合作"):
            reply, consumed = await self.run_command(command, admin=True)
            self.assertTrue(consumed)
            self.assertIn("合作推广专区", reply)
            self.assertNotIn("机器人管理中心", reply)
        self.config["takeover_only"] = True
        reply, consumed = await self.run_command("/合作")
        self.assertTrue(consumed)
        self.assertIn("合作推广专区", reply)
        reply, consumed = await self.run_command("/合作脚本 1")
        self.assertTrue(consumed)
        self.assertIn("黑白脚本", reply)

    async def test_qq_official_violation_mentions_only_valid_openid(self):
        self.config["spam_limit"] = 1000
        self.plugin.action.return_value = False
        openid = "A" * 32
        event = Event(uid=openid, text="https://example.com")
        event.get_platform_name = lambda: "qq_official"
        replies = [reply async for reply in self.plugin.dispatch(event)]
        self.assertEqual(len(replies), 1)
        self.assertTrue(replies[0].startswith(f"<@{openid}>：未获准宣传。"))
        self.assertIn("部分群管操作未执行，请检查平台与权限", replies[0])

        bad_id = "B" * 32 + ":异常尾码"
        event = Event(uid=bad_id, text="https://example.com")
        event.get_platform_name = lambda: "qq_official"
        replies = [reply async for reply in self.plugin.dispatch(event)]
        self.assertEqual(len(replies), 1)
        self.assertTrue(replies[0].startswith("该成员：未获准宣传。"))
        self.assertNotIn("B" * 32, replies[0])
        self.assertIn("部分群管操作未执行，请检查平台与权限", replies[0])

    async def test_other_platform_violation_uses_at_component(self):
        self.config["spam_limit"] = 1000
        event = Event(uid="42", text="https://example.com")
        event.get_platform_name = lambda: "other"
        replies = [reply async for reply in self.plugin.dispatch(event)]
        self.assertEqual(len(replies), 1)
        self.assertIsInstance(replies[0][0], At)
        self.assertEqual(replies[0][0].qq, "42")
        self.assertIsInstance(replies[0][1], Plain)
        self.assertEqual(replies[0][1].text, "：未获准宣传。")

        event = Event(uid="<无效>", text="https://example.com")
        event.get_platform_name = lambda: "other"
        replies = [reply async for reply in self.plugin.dispatch(event)]
        self.assertEqual(replies, ["该成员：未获准宣传。"])

    async def test_spam_and_words_block(self):
        self.config["spam_limit"] = 1
        await self.run_command("hello")
        reply, consumed = await self.run_command("hello")
        self.assertTrue(consumed)
        self.assertIn("过快", reply_text(reply))
        self.plugin.cooldowns.clear()
        self.config["blocked_words"] = ["forbidden"]
        reply, consumed = await self.run_command("forbidden")
        self.assertTrue(consumed)
        self.assertIn("违禁词", reply_text(reply))

    async def test_takeover_only_does_not_handle_other_commands(self):
        self.config["takeover_only"] = True
        self.assertEqual(await self.run_command("/签到"), (None, False))
        self.assertEqual(await self.run_command("/ai hello", private=True), (None, False))
        await self.run_command("/紧急接管", admin=True)
        self.assertTrue(self.plugin.group(self.key)["takeover"]["active"])

    async def test_owner_binding_private_and_platform_scoped(self):
        self.config["owner_password"] = "test-fixture-only-123456"
        await self.run_command("/绑定主人 test-fixture-only-123456")
        self.assertEqual(self.plugin.state["owners"], [])
        await self.run_command("/绑定主人 test-fixture-only-123456", private=True)
        self.assertTrue(self.plugin.owner(Event()))
        other = Event()
        other.get_platform_name = lambda: "other"
        self.assertFalse(self.plugin.owner(other))

    async def test_verification_restored_and_answer_required(self):
        self.config["enable_verify"] = True
        await self.plugin._welcome(self.key, self.plugin.group(self.key), "10", Event())
        self.plugin.save()
        other = MAIN.LeoCustom(types.SimpleNamespace(), self.config)
        pending = other.verify[(self.key, "10")]
        self.assertEqual(len(other.verify), 1)
        reply, consumed = await self.run_command("/验证 " + pending["answer"])
        self.assertTrue(consumed)
        self.assertIn("通过", reply)
        self.assertNotIn((self.key, "10"), self.plugin.verify)

    async def test_maintenance_and_clear(self):
        await self.run_command("/维护 10m", admin=True)
        reply, _ = await self.run_command("/签到")
        self.assertIn("维护中", reply)
        await self.run_command("/解除维护", admin=True)
        reply, _ = await self.run_command("/签到")
        self.assertIn("积分", reply)

    async def test_cloud_failure_keeps_local_state(self):
        self.config.update(supabase_url="https://example.invalid", supabase_key="test-fixture-only")
        self.plugin.cloud_row = AsyncMock(side_effect=OSError("offline"))
        group = self.plugin.group(self.key)
        group["takeover"] = {"active": True, "updated": 1}
        self.assertIn("本机", await self.plugin.sync(self.key, group))
        self.assertTrue(group["takeover"]["active"])

    async def test_game_and_hwid_secret_not_in_group(self):
        reply, _ = await self.run_command("/海龟汤 开局")
        self.assertIn("园丁", reply)
        reply, _ = await self.run_command("/海龟汤 答案")
        self.assertIn("排水", reply)
        reply, _ = await self.run_command("/Junkie重设 test-fixture")
        self.assertIn("私聊", reply)
        self.assertNotIn("test-fixture", reply)

    async def test_catalogue_has_unique_entries_and_dynamic_pagination(self):
        self.config["spam_limit"] = 1000
        catalog = MAIN.CATALOG
        self.assertEqual([row["id"] for row in catalog], list(range(1, len(catalog) + 1)))
        self.assertEqual(len({row["name"] for row in catalog}), len(catalog))
        self.assertEqual(len(catalog), 100 + len(MAIN.WORKBENCH_ADMIN) + len(MAIN.WORKBENCH_PUBLIC) + 1)
        pages = (len(catalog) + 9) // 10
        for page in range(1, pages + 1):
            reply, consumed = await self.run_command(f"/功能目录 {page}")
            self.assertTrue(consumed)
            self.assertIn(f"{page}/{pages}", reply)
        self.assertIn("选项一|选项二", catalog[96]["command"])

    async def test_every_extended_admin_command_is_permission_checked(self):
        for command in MAIN.EXT_ADMIN:
            with self.subTest(command=command):
                reply, consumed = await self.run_command("/" + command)
                self.assertTrue(consumed)
                self.assertIn("管理员权限", reply)

    async def test_group_words_and_domain_overrides_apply(self):
        await self.run_command("/违禁词新增 orange", admin=True)
        self.assertIn("orange", (await self.run_command("/违禁词列表", admin=True))[0])
        self.assertIn("违禁词", reply_text((await self.run_command("orange"))[0]))
        await self.run_command("/违禁词移除 orange", admin=True)
        await self.run_command("/域名白名单新增 example.com", admin=True)
        group = self.plugin.group(self.key)
        self.assertTrue(self.plugin.allowed_domains(group, "https://example.com/path"))
        self.assertFalse(self.plugin.allowed_domains(group, "https://badexample.com"))
        self.assertFalse(self.plugin.allowed_domains(group, "https://example.com https://bad.net"))
        await self.run_command("/域名白名单移除 example.com", admin=True)
        self.assertFalse(self.plugin.allowed_domains(group, "https://example.com"))

    async def test_warning_settings_and_reset(self):
        for command in ("/警告 42 reason", "/刷屏设置 30 12", "/禁言时长设置 20m", "/违规处置设置 kick", "/宣传冷却设置 2h"):
            await self.run_command(command, admin=True)
        group = self.plugin.group(self.key)
        self.assertEqual(group["settings"]["spam_limit"], 12)
        self.assertEqual(group["settings"]["mute_seconds"], 1200)
        self.assertEqual(group["settings"]["violation_action"], "kick")
        self.assertIn("reason", (await self.run_command("/警告查询 42", admin=True))[0])
        await self.run_command("/警告清除 42", admin=True)
        self.assertNotIn("42", group["warnings"])
        await self.run_command("/恢复默认 确认", admin=True)
        self.assertEqual(group["settings"], {})

    async def test_points_transfer_checks_funds_and_conserves_total(self):
        await self.run_command("/积分增加 10 100", admin=True)
        await self.run_command("/积分赠送 42 30")
        members = self.plugin.group(self.key)["members"]
        self.assertEqual(members["10"]["points"], 70)
        self.assertEqual(members["42"]["points"], 30)
        self.assertIn("不足", (await self.run_command("/积分赠送 42 999"))[0])
        self.assertEqual(sum(row["points"] for row in members.values()), 100)
        self.assertIn("格式错误", (await self.run_command("/积分赠送 42 -5"))[0])
        await self.run_command("/积分扣除 42 999", admin=True)
        self.assertEqual(members["42"]["points"], 0)
        await self.run_command("/积分重设 10 确认", admin=True)
        self.assertEqual(members["10"]["points"], 0)

    async def test_notes_are_owned_by_sender(self):
        await self.run_command("/笔记新增 personal note")
        group = self.plugin.group(self.key)
        ident = next(iter(group["notes"]["10"]))
        other = Event(uid="42")
        reply = await self.plugin.handle(other, self.key, "42", "/笔记删除 " + ident, False)
        self.assertIn("找不到", reply[0])
        self.assertIn(ident, group["notes"]["10"])
        await self.run_command("/笔记删除 " + ident)
        self.assertEqual(group["notes"]["10"], {})

    async def test_reminder_due_delivery_retry_and_cancel(self):
        self.plugin.send.return_value = True
        await self.run_command("/提醒新增 5s water")
        group = self.plugin.group(self.key)
        due = group["reminders"][0]["due"]
        await self.plugin.deliver_reminders(group, due + 1)
        self.assertEqual(group["reminders"], [])
        self.plugin.send.assert_awaited()
        await self.run_command("/提醒新增 5s retry")
        self.plugin.send.return_value = False
        due = group["reminders"][0]["due"]
        await self.plugin.deliver_reminders(group, due + 1)
        self.assertEqual(group["reminders"][0]["attempts"], 1)
        self.assertGreater(group["reminders"][0]["due"], due)
        await self.run_command("/提醒取消 " + group["reminders"][0]["id"])
        self.assertEqual(group["reminders"], [])

    async def test_poll_vote_change_close_and_host_permission(self):
        await self.run_command("/投票建立 Choose|A|B")
        await self.run_command("/投票 1")
        await self.run_command("/投票 2")
        poll = self.plugin.group(self.key)["poll"]
        self.assertEqual(poll["votes"], {"10": 1})
        other = Event(uid="42")
        reply = await self.plugin.handle(other, self.key, "42", "/投票结束", False)
        self.assertIn("发起人", reply[0])
        self.assertFalse(poll["closed"])
        self.assertIn("已结束", (await self.run_command("/投票结束"))[0])
        self.assertIn("已结束", (await self.run_command("/投票 1"))[0])

    async def test_feedback_resolution_stays_in_group(self):
        await self.run_command("/反馈 issue")
        record = self.plugin.state["feedback"][0]
        self.assertIn("待处理", (await self.run_command("/反馈列表", admin=True))[0])
        await self.run_command("/反馈结案 " + record["id"], admin=True)
        self.assertTrue(record["resolved"])
        self.plugin.state["feedback"].append({**record, "group": "other", "id": "other"})
        await self.run_command("/反馈清除 确认", admin=True)
        self.assertEqual(len(self.plugin.state["feedback"]), 1)
        self.assertEqual(self.plugin.state["feedback"][0]["group"], "other")

    async def test_rules_welcome_announcements_and_traffic(self):
        await self.run_command("/群规设置 be kind", admin=True)
        self.assertEqual((await self.run_command("/群规"))[0], "be kind")
        await self.run_command("/欢迎词设置 hi {user}", admin=True)
        self.assertEqual((await self.run_command("/欢迎词预览"))[0], "hi 10")
        await self.run_command("/公告新增 note", admin=True)
        await self.run_command("/公告删除 1", admin=True)
        self.assertEqual(self.plugin.group(self.key)["announcements"], [])
        self.assertGreater(self.plugin.group(self.key)["stats"][self.plugin.date()]["10"], 0)

    async def test_web_api_registration_has_plugin_prefix(self):
        calls = []
        context = types.SimpleNamespace(register_web_api=lambda *args: calls.append(args))
        MAIN.LeoCustom(context, self.config)
        self.assertEqual({call[0] for call in calls}, {"/astrbot_plugin_leo_custom/catalog", "/astrbot_plugin_leo_custom/state", "/astrbot_plugin_leo_custom/operate"})
        self.assertEqual(calls[-1][2], ["POST"])

    async def test_web_authorization_and_settings_cannot_mutate_secrets(self):
        self.plugin.group(self.key)
        body = {"group": self.key, "op": "settings", "patch": {"ai_api_key": "must-not-be-saved"}}
        with self.assertRaises(ValueError):
            await self.plugin.dashboard_operate(body, "unauthorized")
        self.config["dashboard_users"] = ["operator"]
        with self.assertRaises(ValueError):
            await self.plugin.dashboard_operate(body, "operator")
        self.assertNotIn("ai_api_key", self.plugin.group(self.key)["settings"])
        self.assertEqual(self.config["ai_api_key"], "")
        self.assertFalse(self.plugin.web_authorized(None))

    async def test_web_projection_never_exposes_config_or_verify_answers(self):
        self.config.update(ai_api_key="fixture-secret-ai", supabase_key="fixture-secret-db", owner_password="fixture-secret-owner", integration_token="fixture-secret-bridge")
        self.plugin.group(self.key)
        self.plugin.verify[(self.key, "42")] = {"answer": "fixture-answer", "expires": 0}
        self.plugin.state["owners"] = ["fixture-owner-identity"]
        view = json.dumps(self.plugin.dashboard_snapshot())
        for secret in ("fixture-secret-ai", "fixture-secret-db", "fixture-secret-owner", "fixture-secret-bridge", "fixture-answer", "fixture-owner-identity"):
            self.assertNotIn(secret, view)

    async def test_web_actions_validate_before_mutation_and_are_audited(self):
        self.config["dashboard_users"] = ["operator"]
        group = self.plugin.group(self.key)
        async def op(operation, **data):
            return await self.plugin.dashboard_operate({"group": self.key, "op": operation, **data}, "operator")
        await op("feature", name="AI", enabled=False)
        self.assertFalse(self.plugin.enabled(group, "ai"))
        await op("announcement_add", text="notice")
        await op("announcement_delete", index=0)
        await op("settings", patch={"spam_window": 20})
        self.assertEqual(group["settings"]["spam_window"], 20)
        with self.assertRaises(ValueError):
            await op("settings", patch={"spam_window": 40, "spam_limit": -1})
        self.assertEqual(group["settings"]["spam_window"], 20)
        await op("maintenance", seconds=0)
        await op("points", user="42", delta=20)
        self.assertEqual(group["members"]["42"]["points"], 20)
        await op("whitelist", user="42", allowed=True)
        self.assertTrue(group["ads"]["42"]["allowed"])
        self.assertGreater(len(self.plugin.state["web_audit"]), 0)
        with self.assertRaises(ValueError):
            await op("arbitrary_code")
        self.config["takeover_only"] = True
        with self.assertRaises(ValueError):
            await op("points", user="42", delta=1)

    async def test_junkie_private_does_not_persist_card(self):
        self.plugin.integration = AsyncMock(return_value="ok")
        await self.run_command("/Junkie重设 fixture-license-only", private=True)
        self.plugin.integration.assert_awaited_once()
        self.plugin.save()
        self.assertNotIn("fixture-license-only", self.plugin.state_path.read_text(encoding="utf-8"))

    async def test_web_http_handlers_reject_unauthorized_and_accept_allowed_user(self):
        web = types.ModuleType("astrbot.api.web")
        web.request = types.SimpleNamespace(username=None, json=AsyncMock(return_value={}))
        web.error_response = lambda message, status_code=400: {"error": message, "status": status_code}
        web.json_response = lambda data: data
        with patch.dict(sys.modules, {"astrbot.api.web": web}):
            self.assertEqual((await self.plugin.web_catalog())["status"], 401)
            web.request.username = "guest"
            self.assertEqual((await self.plugin.web_catalog())["count"], len(MAIN.CATALOG))
            self.assertEqual((await self.plugin.web_state())["status"], 403)
            self.assertEqual((await self.plugin.web_operate())["status"], 403)
            self.config["dashboard_users"] = ["operator"]
            web.request.username = "operator"
            self.plugin.group(self.key)
            web.request.json.return_value = {"group": self.key, "op": "rules", "text": "kindness"}
            self.assertIn("message", await self.plugin.web_operate())
            self.assertEqual((await self.plugin.web_state())["groups"][0]["rules"], "kindness")
            self.plugin.alive = False
            self.assertEqual((await self.plugin.web_state())["status"], 503)

    async def test_native_view_files_and_bridge_are_consistent(self):
        page = ROOT / "views/leo-custom"
        html = (page / "index.html").read_text(encoding="utf-8")
        script = (page / "app.js").read_text(encoding="utf-8")
        self.assertIn('name: leo-custom', (ROOT / "metadata.yaml").read_text(encoding="utf-8"))
        for asset in ("style.css", "app.js", "icon.svg"):
            self.assertTrue((page / asset).exists())
        self.assertIn("window.AstrBotPluginView", script)
        self.assertIn('bridge.apiGet("catalog")', script)
        self.assertIn('bridge.apiPost("operate"', script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("innerHTML", script)
        self.assertNotIn("window.confirm", script)
        self.assertIn('id="confirm-dialog"', html)

    async def test_native_onebot_join_notices_welcome_without_counting_as_chat(self):
        self.config["enable_verify"] = True
        event = Event()
        event.message_obj.raw_message = {"post_type": "notice", "notice_type": "group_increase"}
        replies = [reply async for reply in self.plugin.dispatch(event)]
        self.assertEqual(replies, [])
        self.plugin.send.assert_awaited_once()
        self.assertIn((self.key, "10"), self.plugin.verify)
        self.assertEqual(self.plugin.group(self.key)["stats"], {})
        await self.run_command("关闭 人机验证", admin=True)
        self.assertNotIn((self.key, "10"), self.plugin.verify)

    async def test_takeover_only_ignores_join_notices_and_reminders(self):
        self.config.update(enable_verify=True, takeover_only=True)
        event = Event()
        event.message_obj.raw_message = {"post_type": "notice", "notice_type": "group_increase"}
        self.assertEqual([reply async for reply in self.plugin.dispatch(event)], [])
        group = self.plugin.group(self.key)
        group["reminders"] = [{"id": "test", "user": "10", "text": "hi", "due": 0}]
        await self.plugin.deliver_reminders(group, 100)
        self.plugin.send.assert_not_awaited()
        self.assertEqual(len(group["reminders"]), 1)

    async def test_bom_json_and_integer_validation(self):
        target = Path(self.tmp.name) / "bom.json"
        target.write_text('{"ok": true}', encoding="utf-8-sig")
        self.assertEqual(self.plugin._read(target, {}), {"ok": True})
        for value in (True, 1.5, None):
            with self.assertRaises(ValueError):
                self.plugin.bounded(value, 0, 10)

    def wb(self, command, argument="", uid="10", admin=True):
        return self.plugin.workbench_command(self.plugin.group(self.key), uid, command, argument, admin, self.key)

    def wb_data(self):
        return self.plugin.workbench_data(self.plugin.group(self.key))

    async def test_workbench_routes_persist_and_toggle(self):
        reply, used = await self.run_command('/待办添加 完成读书计划')
        self.assertTrue(used)
        self.assertIn('已创建', reply)
        self.plugin.save()
        restored = MAIN.LeoCustom(types.SimpleNamespace(), self.config)
        self.assertEqual(len(restored.workbench_data(restored.group(self.key))['todos']), 1)
        await self.run_command('关闭 扩展工作台', admin=True)
        self.assertIn('已关闭', (await self.run_command('/待办列表'))[0])

    async def test_workbench_todos_have_owner_and_completion(self):
        self.wb('待办添加', 'review')
        ident = next(iter(self.wb_data()['todos']))
        self.assertIn('review', self.wb('待办列表'))
        for command in ('待办完成', '待办重开', '待办删除'):
            with self.assertRaises(ValueError):
                self.wb(command, ident, uid='42')
        self.wb('待办完成', ident)
        self.assertIn('[完成]', self.wb('待办列表'))
        self.wb('待办重开', ident)
        self.assertIn('[待办]', self.wb('待办列表'))
        self.wb('待办删除', ident)
        self.assertEqual(self.wb_data()['todos'], {})

    async def test_workbench_habit_daily_idempotence_and_streak(self):
        self.wb('习惯建立', '阅读')
        ident = next(iter(self.wb_data()['habits']))
        self.wb('习惯打卡', ident)
        self.assertIn('已打卡', self.wb('习惯打卡', ident))
        self.assertEqual(len(self.wb_data()['habits'][ident]['dates']), 1)
        self.assertIn('连续 1 天', self.wb('习惯统计', ident))
        self.assertIn('阅读', self.wb('习惯列表'))
        with self.assertRaises(ValueError):
            self.wb('习惯删除', ident, uid='42')
        self.wb('习惯删除', ident)
        self.assertEqual(self.wb_data()['habits'], {})

    async def test_workbench_bookmarks_are_scoped_and_do_not_fetch(self):
        for url in ('javascript:alert(1)', 'https://secret:password@example.com'):
            with self.assertRaises(ValueError):
                self.wb('书签收藏', 'bad|' + url)
        self.wb('书签收藏', 'Docs|https://example.com/docs')
        ident = next(iter(self.wb_data()['bookmarks']))
        self.assertIn('Docs', self.wb('书签列表'))
        self.assertIn('Docs', self.wb('书签搜索', 'DOCS'))
        self.assertNotIn('Docs', self.wb('书签列表', uid='42'))
        with self.assertRaises(ValueError):
            self.wb('书签删除', ident, uid='42')
        self.wb('书签删除', ident)

    async def test_workbench_proposal_review_and_vote_idempotence(self):
        self.wb('提案提交', '周末读书会')
        ident = next(iter(self.wb_data()['proposals']))
        self.wb('提案支持', ident, uid='42', admin=False)
        self.wb('提案支持', ident, uid='42', admin=False)
        self.assertIn('支持 1 人', self.wb('提案列表'))
        self.wb('提案取消支持', ident, uid='42', admin=False)
        self.assertIn('支持 0 人', self.wb('提案列表'))
        with self.assertRaises(ValueError):
            self.wb('提案处理', ident + ' 采纳', uid='42', admin=False)
        self.wb('提案处理', ident + ' 采纳')
        self.assertIn('结束评审', self.wb('提案支持', ident, uid='42'))
        self.wb('提案处理', ident + ' 待评审')
        with self.assertRaises(ValueError):
            self.wb('提案撤回', ident, uid='42')
        self.wb('提案撤回', ident)

    async def test_workbench_activity_capacity_cancellation_and_reopen(self):
        self.wb('活动创建', '读书会|1')
        ident = next(iter(self.wb_data()['activities']))
        self.wb('活动报名', ident)
        self.assertIn('已报名', self.wb('活动报名', ident))
        self.assertIn('满员', self.wb('活动报名', ident, uid='42'))
        self.wb('活动退出', ident)
        self.wb('活动报名', ident, uid='42')
        self.wb('活动截止', ident)
        self.assertIn('42', self.wb('活动名单', ident))
        self.assertIn('已截止', self.wb('活动列表'))
        self.assertIn('截止', self.wb('活动报名', ident))
        self.wb('活动重开', ident)
        self.assertIn('报名中', self.wb('活动列表'))
        self.wb('活动删除', ident)
        self.assertEqual(self.wb_data()['activities'], {})

    async def test_workbench_shop_stock_points_refund_and_redemption(self):
        group = self.plugin.group(self.key)
        self.wb('商品上架', '读书会徽章|20|1')
        product = next(iter(self.wb_data()['products']))
        self.assertIn('徽章', self.wb('积分商城'))
        self.assertIn('积分不足', self.wb('兑换', product))
        self.plugin.member(group, '10')['points'] = 40
        self.wb('兑换', product)
        order = next(iter(self.wb_data()['orders']))
        self.assertIn('库存不足', self.wb('兑换', product, uid='42'))
        self.assertEqual(group['members']['10']['points'], 20)
        self.assertIn(order, self.wb('我的兑换'))
        self.assertNotIn(order, self.wb('我的兑换', uid='42'))
        self.assertIn(order, self.wb('兑换订单'))
        with self.assertRaises(ValueError):
            self.wb('兑换退款', order, uid='42', admin=False)
        self.wb('兑换退款', order)
        self.assertEqual(group['members']['10']['points'], 40)
        self.assertEqual(self.wb_data()['products'][product]['stock'], 1)
        with self.assertRaises(ValueError):
            self.wb('兑换退款', order)
        self.wb('兑换', product)
        new_order = list(self.wb_data()['orders'])[-1]
        self.wb('兑换核销', new_order)
        with self.assertRaises(ValueError):
            self.wb('兑换退款', new_order)
        self.wb('商品补货', product + ' 3')
        self.wb('商品下架', product)
        self.assertEqual(self.wb_data()['products'][product]['stock'], 0)

    async def test_workbench_keyword_response_runs_after_moderation(self):
        self.wb('关键词添加', '你好|欢迎 {user}')
        self.assertIn('欢迎 10', self.wb('关键词测试', '你好'))
        self.assertIn('你好', self.wb('关键词列表'))
        self.assertIn('欢迎 10', (await self.run_command('你好'))[0])
        self.wb('关键词删除', '你好')
        self.assertEqual(self.wb_data()['keywords'], {})
        self.wb('关键词添加', '暂停测试|不应在维护中回复')
        self.plugin.group(self.key)['maintenance'] = MAIN.time.time() + 100
        self.assertEqual(await self.run_command('暂停测试'), (None, False))
        self.plugin.group(self.key)['maintenance'] = 0
        await self.run_command('关闭 扩展工作台', admin=True)
        self.assertEqual(await self.run_command('暂停测试'), (None, False))
        await self.run_command('开启 扩展工作台', admin=True)
        self.wb('关键词添加', '测试违禁|不应出现')
        self.plugin.group(self.key)['settings']['blocked_words'] = ['测试违禁']
        self.assertNotIn('不应出现', (await self.run_command('测试违禁'))[0])

    async def test_workbench_snapshots_do_not_restore_points_or_secrets(self):
        group = self.plugin.group(self.key)
        group['rules'] = 'old'
        self.config['ai_api_key'] = 'fixture-only'
        self.wb('配置快照', 'stable')
        group['rules'] = 'new'
        self.plugin.member(group, '10')['points'] = 99
        self.assertIn('stable', self.wb('快照列表'))
        with self.assertRaises(ValueError):
            self.wb('快照恢复', 'stable')
        self.wb('快照恢复', 'stable 确认')
        self.assertEqual(group['rules'], 'old')
        self.assertEqual(group['members']['10']['points'], 99)
        self.assertNotIn('fixture-only', json.dumps(self.wb_data()['snapshots']))
        self.wb('快照删除', 'stable 确认')
        self.assertEqual(self.wb_data()['snapshots'], {})

    async def test_workbench_tags_cases_and_batch_points_validation(self):
        self.wb('成员标签', '42|志愿者')
        self.assertEqual(self.wb('标签查询', '42'), '志愿者')
        self.wb('标签删除', '42')
        self.assertIn('尚无', self.wb('标签查询', '42'))
        self.state_feedback = [{'id': 'case', 'group': self.key, 'resolved': True}, {'id': 'other', 'group': 'other'}]
        self.plugin.state['feedback'] = self.state_feedback
        self.wb('案件认领', 'case')
        self.wb('案件重开', 'case')
        self.wb('案件备注', 'case 已联系反馈人')
        self.assertFalse(self.state_feedback[0]['resolved'])
        self.assertEqual(self.state_feedback[0]['assignee'], '10')
        self.assertEqual(self.state_feedback[0]['comments'][0]['text'], '已联系反馈人')
        with self.assertRaises(ValueError):
            self.wb('案件认领', 'other')
        group = self.plugin.group(self.key)
        with self.assertRaises(ValueError):
            self.wb('批量积分', '42,invalid|10')
        self.assertNotIn('42', group['members'])
        self.wb('批量积分', '42,42,43|10')
        self.assertEqual(group['members']['42']['points'], 10)
        self.assertEqual(group['members']['43']['points'], 10)
        self.assertIn('成员', self.wb('管理报告'))
        self.assertIn('批量积分', self.wb('操作审计'))

    async def test_workbench_profiles_random_tools_and_calculator_reject_code(self):
        self.wb('个人简介', '喜欢阅读')
        self.assertIn('阅读', self.wb('查看简介', '10', uid='42'))
        self.wb('清除简介')
        self.assertIn('尚未', self.wb('查看简介'))
        self.assertEqual(self.wb('计算', '(2+3)*4'), '20')
        for expression in ('__import__("os").getcwd()', '9**999999', 'True+1', '1/0', '[1]*10', '1e999', '1<<999999'):
            self.assertIn('仅支持', self.wb('计算', expression))
        self.assertIn('合计', self.wb('掷骰', '2d6'))
        self.assertIn(self.wb('抛硬币'), ('正面', '反面'))
        self.assertIn(self.wb('帮我选', 'a|b').split('：')[-1], ('a', 'b'))
        self.assertEqual(set(value.split('. ')[-1] for value in self.wb('打乱顺序', 'a|b|c').splitlines()), {'a', 'b', 'c'})
        grouped = self.wb('随机分组', '2|a,b,c,d')
        self.assertEqual(len(grouped.splitlines()), 2)
        self.assertIn('汉字 2', self.wb('文本统计', '你好 x'))
        self.assertIn('7 天', self.wb('日期间隔', '2026-12-25|2027-01-01'))
        self.assertIn('25 分钟', self.wb('番茄钟'))
        self.assertEqual(self.plugin.group(self.key)['reminders'][0]['user'], '10')
        self.assertIn('/待办添加', self.wb('工作台帮助', admin=False))
        self.assertNotIn('/批量积分', self.wb('工作台帮助', admin=False))

    async def test_maintenance_editor_validates_then_publishes_and_restores(self):
        self.config['dashboard_users'] = ['operator']
        group = self.plugin.group(self.key)
        draft = {'type': '系统维护', 'title': '升级中', 'message': '请稍后再试', 'footer': '感谢等待', 'mode': 'relative', 'seconds': 300}
        with self.assertRaises(ValueError):
            await self.plugin.dashboard_operate({'group': self.key, 'op': 'maintenance_publish', 'draft': dict(draft, seconds=-1)}, 'operator')
        self.assertEqual(group['maintenance'], 0)
        await self.plugin.dashboard_operate({'group': self.key, 'op': 'maintenance_publish', 'draft': draft}, 'operator')
        self.assertEqual(group['maintenance_page']['title'], '升级中')
        self.assertIn('升级中', (await self.run_command('/积分'))[0])
        self.plugin.save()
        restored = MAIN.LeoCustom(types.SimpleNamespace(), self.config)
        self.assertEqual(restored.group(self.key)['maintenance_page']['title'], '升级中')
        future = (MAIN.dt.datetime.now(MAIN.UTC) + MAIN.dt.timedelta(minutes=10)).isoformat()
        await self.plugin.dashboard_operate({'group': self.key, 'op': 'maintenance_publish', 'draft': dict(draft, mode='absolute', until=future)}, 'operator')
        self.assertGreater(group['maintenance'], MAIN.time.time() + 500)

    async def test_web_workbench_permissions_group_scope_and_secret_projection(self):
        self.config['dashboard_users'] = ['operator']
        group = self.plugin.group(self.key)
        body = {'group': self.key, 'op': 'workbench', 'command': '关键词添加', 'argument': 'hi|hello'}
        with self.assertRaises(ValueError):
            await self.plugin.dashboard_operate(body, 'stranger')
        await self.plugin.dashboard_operate(body, 'operator')
        self.assertIn('hi', self.wb_data()['keywords'])
        self.assertEqual(self.plugin.workbench_data(self.plugin.group('other'))['keywords'], {})
        with self.assertRaises(ValueError):
            await self.plugin.dashboard_operate(dict(body, command='待办列表'), 'operator')
        self.config['ai_api_key'] = 'never-project-fixture'
        self.wb('待办添加', 'private-content-fixture')
        self.assertNotIn('never-project-fixture', json.dumps(self.plugin.dashboard_snapshot()))
        self.assertNotIn('private-content-fixture', json.dumps(self.plugin.dashboard_snapshot()))
        with patch.dict('os.environ', {'LEO_CUSTOM_AI_API_KEY': 'environment-fixture'}):
            self.assertEqual(self.plugin.cfg('ai_api_key'), 'environment-fixture')


if __name__ == "__main__":
    unittest.main()
