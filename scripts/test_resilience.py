from copy import deepcopy
import datetime as dt
import json
import os
from pathlib import Path
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build_data
import run_dashboard
from economy import merge_releases
from report_store import full, read, save
from session import NY, plan, trading_day


class SafeRelease(unittest.TestCase):
    def setUp(self):
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.live=Path(folder.name)/"dashboard.json"
        self.backup=Path(folder.name)/"good.json"
        self.original=json.loads(Path("dashboard.last-good.json").read_text())
        self.original.update(day="2026-12-22",at="2026-12-22T21:35:00+00:00")
        self.next={**deepcopy(self.original),"day":"2026-12-23","at":"2026-12-23T21:40:00+00:00"}
        save(self.live,self.original)
        save(self.backup,self.original)
        self.assertTrue(full(self.original))
        for ctx in (patch.dict(os.environ,GITHUB_EVENT_NAME="workflow_dispatch",GITHUB_OUTPUT=""),
                    patch("run_dashboard.time.sleep")):
            ctx.start()
            self.addCleanup(ctx.stop)

    def simulate(self,writer,task="build"):
        with patch("run_dashboard.collect",side_effect=writer):
            run_dashboard.run(task,self.live,self.backup)

    def test_hang_then_recovery(self):
        attempts=[]
        def source(task,path,fast):
            attempts.append(fast)
            if not fast:
                path.write_text('{"day":')
                raise TimeoutExpired("collector",1)
            self.assertEqual(read(path),self.original)
            save(path,self.next)
        self.simulate(source)
        self.assertEqual(attempts,[False,True])
        self.assertEqual(read(self.live),self.next)
        self.assertEqual(read(self.backup),self.next)

    def test_never_publish_corruption_or_invalid_prices(self):
        broken=deepcopy(self.next)
        broken["stocks"][0]["close"]=float("nan")
        for payload in ("", "{}", '{"stocks":[]}', json.dumps(broken)):
            with self.assertRaises(SystemExit):
                self.simulate(lambda task,path,fast:path.write_text(payload))
            self.assertEqual(read(self.live),self.original)
            self.assertEqual(read(self.backup),self.original)

    def test_new_partial_is_retried_and_not_promoted_to_backup(self):
        self.next["stocks"][0]["pc"]=None
        self.simulate(lambda task,path,fast:save(path,self.next))
        self.assertEqual(read(self.live),self.next)
        self.assertEqual(read(self.backup),self.original)
        self.assertEqual(plan(dt.datetime(2026,12,23,17,17,tzinfo=NY),self.next),"build")

    def test_do_not_degrade_same_session(self):
        reduced=deepcopy(self.original)
        reduced["news"].pop()
        with self.assertRaises(SystemExit):
            self.simulate(lambda task,path,fast:save(path,reduced))
        self.assertEqual(read(self.live),self.original)

    def test_corrupt_file_can_recover_without_network_but_flags_staleness(self):
        self.live.write_text("bad data")
        output=self.live.parent/"out"
        with patch.dict(os.environ,GITHUB_OUTPUT=str(output)):
            self.simulate(lambda task,path,fast:None)
        self.assertEqual(read(self.live),self.original)
        self.assertEqual(output.read_text().strip(),"restored=true")

    def test_old_report_is_not_success_on_a_new_session(self):
        with patch.dict(os.environ,GITHUB_EVENT_NAME="schedule"),self.assertRaises(SystemExit):
            self.simulate(lambda task,path,fast:None)
        self.assertEqual(read(self.live)["at"],self.original["at"])

    def test_closed_market(self):
        for d in ("2026-12-25","2027-01-01","2027-03-26","2027-07-05","2027-11-25","2027-12-24"):
            self.assertFalse(trading_day(dt.date.fromisoformat(d)))
        self.assertTrue(trading_day(dt.date(2026,12,24)))
        self.assertTrue(trading_day(dt.date(2027,12,31)))

    def test_economic_schedule_cannot_erase_actuals(self):
        current=[dict(name="GDP",act="4.3%"),dict(name="PCE",act="–")]
        fresh=[dict(name="GDP",act="–"),dict(name="PCE",act="0.2%")]
        self.assertEqual(merge_releases(current,fresh),[current[0],fresh[1]])

    def test_one_bad_ticker_does_not_cancel_others(self):
        with patch.object(build_data,"prices",{"AMZN":dict(close=273.24)},create=True), \
             patch.object(build_data,"collect",side_effect=KeyError("provider")):
            stock,news=build_data.pack_for("AMZN")
            self.assertEqual((stock["close"],stock["pc"],news),(273.24,None,[]))
