import datetime
import os
import time

import pytest

from Setup.APIcommon import importLastRun
from Setup.Doc import search_for_tracker
from Setup.Outlook import initProject, autorunWFComments
from Setup.config import config, refreshTracker
from b_Workflow.WorkflowComments import uploadWFTracker, main, addWorkflowData,load_workflows
from b_Workflow.Workflow import getAllWorkflows, getWorkflows
from z_testing.test_Doc import TestDoc
from z_testing.test_config import TestConfig


class TestWF:
    @pytest.mark.integration
    def test_addworkflowdatacustom(self):
        tconfig = TestConfig()
        tconfig.init_ea()
        main(forceAll=False)

    #Verify incremental updates matches data from a full refresh
    @pytest.mark.integration
    def test_update_workflows(self):
        tconfig = TestConfig()
        tconfig.init_UTC()
        FILEPATH: str = config.project().getWFExportDataLocation()
        pickle_path = r"C:\Users\nicole.millinship\PycharmProjects\AconexPython\b_Workflow\Pickle\new_only.pkl"

        lastrun = importLastRun(FILEPATH)

        params = "&updated_after=" + datetime.datetime.strftime(lastrun, "%Y-%m-%dT%H:%M:%S.%fZ")
        wfNewXML = getWorkflows(config, params)
        existing_workflows = load_workflows(pickle_path)
        workflow_data = addWorkflowData(wfNewXML, pickle_path,existing_workflows=existing_workflows)

        pickle_path = r"C:\Users\nicole.millinship\PycharmProjects\AconexPython\b_Workflow\Pickle\full_reload.pkl"
        wfXML = getAllWorkflows(config)
        workflow_data_forced = addWorkflowData(wfXML, pickle_path,existing_workflows=None)

        self.compare_workflow_data(workflow_data, workflow_data_forced)

    def compare_workflow_data(self, old_data, new_data):
        def to_rows(data):
            return [
                dict(zip(data.keys(), values))
                for values in zip(*data.values())
            ]

        old_rows = to_rows(old_data)
        new_rows = to_rows(new_data)

        key_fields = [
            "Document Number",
            "Workflow Number",
            "Step Name",
            "Date In"
        ]

        def get_key(row):
            return tuple(row[k] for k in key_fields)

        old_lookup = {get_key(row): row for row in old_rows}
        new_lookup = {get_key(row): row for row in new_rows}

        for key in old_lookup.keys() | new_lookup.keys():
            old = old_lookup.get(key)
            new = new_lookup.get(key)

            if old is None:
                print(f"\nSECOND ONLY: {key}")
                continue

            if new is None:
                print(f"\nFIRST ONLY: {key}")
                continue

            differences = {
                column: (old[column], new[column])
                for column in old
                if old[column] != new[column]
            }

            if differences:
                print(f"\nDIFFERENCES: {key}")

                for column, (old_value, new_value) in differences.items():
                    print(f"  {column}:")
                    print(f"    FIRST ONLY: {old_value!r}")
                    print(f"    SECOND ONLY: {new_value!r}")

    def test_trackingids(self):
        trackingids = ["123", "456", "789", "111", "222", "333", "444", "567"]
        search_query = "trackingid:{}".format(" OR trackingid:".join(trackingids))
        print(search_query)

    @pytest.mark.integration
    def test_importlastrun(self):
        tconfig = TestConfig()

        for i in range(1, 3):
            if i == 1:
                tconfig.init_JFW()
            if i == 2:
                tconfig.init_CDC()
            if i == 3:
                tconfig.init_CMUH()
            filepath = config.project().getWFExportDataLocation()
            last_run_date = importLastRun(filepath)
            assert last_run_date is not None


    @pytest.mark.integration
    def wftrackerpath(self):
        exp_filepath = config.project().getWFExportDataLocation()
        assert os.path.exists(exp_filepath)
        tracker_filepath = exp_filepath.replace("ExportedData.xlsx", "Workflow Tracker.xlsx")
        return tracker_filepath

    @pytest.mark.integration
    def test_search_tracker(self):
        tconfig = TestConfig()
        tconfig.init_CMUH()
        docnumber = config.project().getWFTrackerNumber()
        dategen = datetime.datetime.now().strftime("%Y/%m/%d %H:%M")
        search_for_tracker(config, config.project().getWFExportDataLocation(), docnumber, dategen, silent=False)


    @pytest.mark.integration
    #upload only, no refresh
    def test_upload_wftracker(self):
        tconfig = TestConfig()
        tconfig.init_SPR()
        assert uploadWFTracker(config, self.wftrackerpath(), True)

    @pytest.mark.integration
    def test_throttle_upload(self, caplog):
        self.test_upload_wftracker()
        self.test_upload_wftracker()
        assert caplog.records[-1].message != "Failed to supersede"


    @pytest.mark.integration
    #refresh then upload
    def test_refresh_wftracker(self):
        tconfig = TestConfig()
        tconfig.init_WPS()

        dategen = refreshTracker(self.wftrackerpath(), accept_time_diff=True)
        assert type(dategen) == str

    @pytest.mark.integration
    def test_refresh_and_upload(self):
        tconfig = TestConfig()
        tconfig.init_JFW()

        assert uploadWFTracker(config, self.wftrackerpath(), False)

    @pytest.mark.integration
    #Test full wf tracker update, refresh and upload
    def test_run_WFTracker(self):
        tconfig = TestConfig()
        
        tconfig.init_CDC()

        assert main(forceAll=True) == True

    @pytest.mark.integration
    def test_run_WFTracker_NewData(self):
        tconfig = TestConfig()

        tconfig.init_ea()
        main(forceAll=False)

    @pytest.mark.integration
    def test_autorun(self):
        projects = ["LRI UTC", "MMUH UTC", "Northampton JAWS"]
        for projectname in projects:
            initProject(projectname, "projectnames", False)
            success = autorunWFComments(False, projectname)
            if projectname == "Wolverhampton Police":
                assert config.project().projectName() == "Wolverhampton Police"
                assert config.project().getWFPickleLocation().endswith("WPS - mails.pkl")
                assert config.project().getWFExportDataLocation().endswith("WPS - ExportedData.xlsx")

            if projectname == "MMUH UTC":
                assert config.project().projectName() == "MMUH UTC"
                test_doc = TestDoc()
                test_doc.test_docfields()

            assert success


    #TODO
    @pytest.mark.integration
    def upload_all_WF_Trackers(self):
        tconfig = TestConfig()
        tconfig.init_JFW()

        exp_filepath = config.project().getWFExportDataLocation()
        tracker_filepath = exp_filepath.replace("ExportedData.xlsx", "Workflow Tracker.xlsx")
        search_for_tracker(config, tracker_filepath, config.project().getWFTrackerNumber(), dategen="")