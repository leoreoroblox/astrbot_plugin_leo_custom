"""Every added command is exercised with actual state transitions, not mocks."""
import copy
import json
import unittest

import test_plugin as fixtures
from test_plugin import MAIN, Event


class CommunityTests(unittest.TestCase):
    setUp = fixtures.PluginTests.setUp
    tearDown = fixtures.PluginTests.tearDown

    def test_all_532_commands_have_observable_workflows(self):
        covered = set()
        group = self.plugin.group(self.key)
        for domain, (kind, _) in MAIN.COMMUNITY_DOMAINS.items():
            commands = {action: command for command, (name, action) in MAIN.COMMUNITY_COMMANDS.items() if name == domain}

            def run(action, argument='', user='10'):
                command = commands[action]
                covered.add(command)
                return self.plugin.workbench_command(group, user, command, argument, command in MAIN.WORKBENCH_ADMIN, self.key)

            run('create', '项目甲|这是项目说明|2')
            ident = next(iter(group['community'][domain]))

            def call(action, tail='', user='10'):
                return run(action, ident + ('|' + tail if tail else ''), user)

            call('edit', '修改后标题|修改后说明')
            if kind == 'quiz':
                call('add_question', '一加一|2|用手指数')
                call('add_question', '二加二|4|四')
                questions = list(group['community'][domain][ident]['questions'])
                call('remove_question', questions[-1])
                call('add_question', '三加三|6|六')
                self.assertIn('一加一', call('answers'))
            call('publish')
            self.assertIn('修改后标题', run('list'))
            self.assertIn('修改后说明', call('detail'))
            call('favorite')
            call('favorite')
            self.assertEqual(group['community'][domain][ident]['favorites'], ['10'])
            call('unfavorite')

            if kind == 'enroll':
                call('capacity', '1')
                call('join')
                call('queue', user='11')
                call('unqueue', user='11')
                call('checkin')
                self.assertIn('in', call('mine'))
                call('checkout')
                self.assertIn('签到1', call('attendance'))
                self.assertIn('已签退', call('roster'))
                call('reset_attendance', '10')
                call('leave')
                call('join')
                call('remove', '10')
                self.assertFalse(group['community'][domain][ident]['people'])
            elif kind == 'submission':
                call('submit', '我的文本作品')
                entry = next(iter(group['community'][domain][ident]['entries']))
                call('replace', '新版作品')
                self.assertIn('新版作品', call('mine'))
                self.assertIn('新版作品', call('entries'))
                call('vote', entry, '11')
                call('vote', entry, '11')
                self.assertEqual(group['community'][domain][ident]['entries'][entry]['votes'], ['11'])
                call('unvote', entry, '11')
                call('shortlist', entry + '|是')
                call('award', entry + '|优秀奖')
                call('score', entry + '|90')
                self.assertIn('优秀奖', call('results'))
                call('moderate', entry + '|隐藏')
                self.assertNotIn('新版作品', call('entries'))
                call('withdraw', entry)
            elif kind == 'loan':
                call('stock', '2')
                call('borrow')
                self.assertIn('at', call('myloans'))
                call('renew')
                call('reserve', user='11')
                self.assertIn('1', call('queue', user='11'))
                self.assertIn('可借1', call('availability'))
                self.assertIn('10', call('loans'))
                call('unreserve', user='11')
                call('return')
                call('borrow')
                call('reconcile', '10')
                call('borrow')
                call('lost', '10')
                self.assertEqual(group['community'][domain][ident]['value'], 1)
            elif kind == 'quiz':
                self.assertIn('一加一', call('start'))
                self.assertIn('一加一', call('question'))
                self.assertIn('正确', call('answer', '2'))
                self.assertIn('不计', call('hint'))
                call('skip')
                self.assertIn('正确1', call('record'))
                call('finish')
                self.assertIn('1/2', call('ranking'))
                call('reset_attempt', '10')
                self.assertFalse(group['community'][domain][ident]['attempts'])
            elif kind == 'goal':
                call('target', '100')
                call('unit', '分钟')
                call('goal_join')
                call('log', '20|第一次')
                call('log', '10|第二次')
                call('undo')
                self.assertIn('20/100', call('progress'))
                self.assertIn('第一次', call('history'))
                call('cheer', '10', '11')
                self.assertIn('20/100', call('ranking'))
                call('adjust_progress', '10|50')
                call('reset_progress', '10')
                call('goal_leave')
            else:
                call('post', '讨论主题|正文')
                topic = next(iter(group['community'][domain][ident]['topics']))
                call('reply', topic + '|回复内容', '11')
                reply = next(iter(group['community'][domain][ident]['topics'][topic]['replies']))
                self.assertIn('回复内容', call('thread', topic))
                call('edit_post', topic + '|更新的正文')
                call('like', topic, '11')
                call('unlike', topic, '11')
                call('pin', topic)
                self.assertIn('置顶', call('topics'))
                call('unpin', topic)
                call('lock', topic + '|锁定')
                call('lock', topic + '|解锁')
                call('remove_post', topic + '|' + reply)
                call('forum_withdraw', topic)

            self.assertIn('修改后标题', run('report'))
            call('close')
            call('archive')
            self.assertNotIn('修改后标题', run('list'))
            call('restore')
            self.assertEqual(group['community'][domain][ident]['state'], 'closed')
            call('archive')
            call('delete', '确认')
            self.assertNotIn(ident, group['community'][domain])

        def chain(command, arg='', user='10', admin=False):
            covered.add(command)
            return self.plugin.workbench_command(group, user, command, arg, admin, self.key)

        chain('接龙开局', '你好')
        chain('接龙续写', '好人', '11')
        self.assertIn('你好 → 好人', chain('接龙查看'))
        self.assertIn('2人', chain('接龙结束'))
        self.assertEqual(covered, set(MAIN.COMMUNITY_COMMANDS))

    def test_rejected_mutations_are_atomic_and_private(self):
        group = self.plugin.group(self.key)

        def run(cmd, arg='', uid='10', admin=True):
            return self.plugin.workbench_command(group, uid, cmd, arg, admin, self.key)

        run('设备借用创建', '相机|本地借用登记|1')
        ident = next(iter(group['community']['设备借用']))
        with self.assertRaises(ValueError):
            run('设备借用详情', ident, admin=False)
        run('设备借用发布', ident)
        run('设备借用借出', ident, admin=False)
        baseline = copy.deepcopy(group)
        for command, argument, user, admin in [
            ('设备借用借出', ident, '11', False),
            ('设备借用归档', ident, '10', True),
            ('设备借用库存', ident + '|0', '10', True),
            ('设备借用确认归还', ident + '|10', '11', False),
            ('设备借用归还', ident, '11', False),
        ]:
            with self.subTest(command=command), self.assertRaises(ValueError):
                run(command, argument, user, admin)
            self.assertEqual(group, baseline)
        self.plugin.save()
        other = MAIN.LeoCustom(self.plugin.context, self.config)
        self.assertEqual(other.group(self.key)['community'], group['community'])
        self.assertNotIn('community', other.group('aiocqhttp:99:21'))

    def test_catalog_is_350_plus_350_with_real_unique_routes(self):
        self.assertEqual(len(MAIN.CATALOG), 700)
        self.assertEqual(sum(r['audience'] == 'management' for r in MAIN.CATALOG), 350)
        self.assertEqual(sum(r['audience'] == 'interaction' for r in MAIN.CATALOG), 350)
        self.assertEqual(len(MAIN.COMMUNITY_COMMANDS), 532)
        self.assertEqual(len({r['name'] for r in MAIN.CATALOG}), 700)
        self.assertEqual(json.loads((fixtures.ROOT / 'feature_manifest.json').read_text(encoding='utf-8')), MAIN.CATALOG)
        for cmd, (domain, action) in MAIN.COMMUNITY_COMMANDS.items():
            target = MAIN.EXT_ADMIN if cmd in MAIN.WORKBENCH_ADMIN else MAIN.EXT_PUBLIC
            self.assertIn(cmd, target)

    def test_cross_user_edits_and_closed_writes_are_rejected(self):
        group = self.plugin.group(self.key)

        def run(domain, action, tail='', user='10', admin=False):
            command = next(cmd for cmd, pair in MAIN.COMMUNITY_COMMANDS.items() if pair == (domain, action))
            return self.plugin.workbench_command(group, user, command, tail, admin, self.key)

        for domain, (kind, _) in MAIN.COMMUNITY_DOMAINS.items():
            run(domain, 'create', '标题|说明|2', admin=True)
            ident = next(iter(group['community'][domain]))
            if kind == 'quiz':
                run(domain, 'add_question', ident + '|问题|答案|提示', admin=True)
            run(domain, 'publish', ident, admin=True)
            if kind == 'submission':
                run(domain, 'submit', ident + '|作品')
                entry = next(iter(group['community'][domain][ident]['entries']))
                with self.assertRaises(ValueError):
                    run(domain, 'withdraw', ident + '|' + entry, user='11')
                with self.assertRaises(ValueError):
                    run(domain, 'vote', ident + '|' + entry)
            elif kind == 'goal':
                run(domain, 'goal_join', ident)
                with self.assertRaises(ValueError):
                    run(domain, 'log', ident + '|20|伪造', user='11')
            elif kind == 'forum':
                run(domain, 'post', ident + '|标题|正文')
                topic = next(iter(group['community'][domain][ident]['topics']))
                with self.assertRaises(ValueError):
                    run(domain, 'edit_post', ident + '|' + topic + '|伪造', user='11')
                run(domain, 'lock', ident + '|' + topic + '|锁定', admin=True)
                with self.assertRaises(ValueError):
                    run(domain, 'reply', ident + '|' + topic + '|禁止回复', user='11')
            elif kind == 'quiz':
                run(domain, 'start', ident)
                run(domain, 'hint', ident)
                run(domain, 'answer', ident + '|答案')
                self.assertEqual(group['community'][domain][ident]['attempts']['10']['score'], 0)
                with self.assertRaises(ValueError):
                    run(domain, 'remove_question', ident + '|' + next(iter(group['community'][domain][ident]['questions'])), admin=True)
            run(domain, 'close', ident, admin=True)
            write = {'enroll': ('queue', ''), 'submission': ('submit', '|新稿'), 'loan': ('borrow', ''),
                     'quiz': ('start', ''), 'goal': ('goal_join', ''), 'forum': ('post', '|新帖|正文')}[kind]
            before = copy.deepcopy(group)
            with self.assertRaises(ValueError):
                run(domain, write[0], ident + write[1], user='12')
            self.assertEqual(before, group)

    def test_queue_fairness_and_loan_renewal_limits(self):
        group = self.plugin.group(self.key)

        def run(cmd, arg, uid='10', admin=False):
            return self.plugin.workbench_command(group, uid, cmd, arg, admin, self.key)

        for domain, join, queue, leave in [('社区课程', '报名', '候补', '退报'), ('设备借用', '借出', '预约', '归还')]:
            run(domain + '创建', '标题|说明|1', admin=True)
            ident = next(iter(group['community'][domain]))
            run(domain + '发布', ident, admin=True)
            run(domain + join, ident)
            run(domain + queue, ident, '11')
            run(domain + leave, ident)
            with self.assertRaises(ValueError):
                run(domain + join, ident, '12')
            run(domain + join, ident, '11')
            self.assertEqual(list(group['community'][domain][ident]['people']), ['11'])
            if domain == '设备借用':
                for _ in range(3):
                    run(domain + '续借', ident, '11')
                with self.assertRaises(ValueError):
                    run(domain + '续借', ident, '11')

    def test_chain_owner_and_repeated_words(self):
        group = self.plugin.group(self.key)

        def run(cmd, arg='', uid='10'):
            return self.plugin.workbench_command(group, uid, cmd, arg, False, self.key)

        run('接龙开局', '你好')
        for command, argument, uid in [('接龙续写', '你好', '11'), ('接龙续写', '世界', '11'),
                                        ('接龙结束', '', '11'), ('接龙开局', '好人', '11')]:
            with self.assertRaises(ValueError):
                run(command, argument, uid)
        self.assertEqual(group['word_chain']['words'], ['你好'])

    def test_every_new_admin_route_rejects_members(self):
        for cmd in MAIN.COMMUNITY_COMMANDS.keys() & MAIN.WORKBENCH_ADMIN.keys():
            with self.subTest(command=cmd):
                coroutine = self.plugin.handle(Event(), self.key, '10', '/' + cmd, False)
                try:
                    coroutine.send(None)
                except StopIteration as done:
                    self.assertIn('管理员权限', done.value[0])
                else:
                    self.fail('Unexpected I/O')


if __name__ == '__main__':
    unittest.main()
