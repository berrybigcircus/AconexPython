import copy
import datetime
import os
from typing import Any

import pandas  # for exporting to excel

from Setup.config import config, refreshTracker, get_modification_time
from Setup.Doc import searchForDoc, search_for_tracker, DocFormField, Document

from Setup.APIcommon import cleanOrgName, importLastRun, et_findtagtext

import pickle

from b_Workflow.Workflow import Workflow, Step, getAllWorkflows, getWorkflows

DEFAULT_WORKFLOW_COLUMNS : dict[str, list[str | bool]] = {
    "Document Number": [],
    "Title": [],
    "Revision": [],
    "Created by": [],
    "Workflow Number": [],
    "Workflow Status": [],
    "Date In": [],
    "Step Name": [],
    "Assigned to Org": [],
    "Step Outcome": [],
    "Date of Comments": [],
    "Comments": [],
    "Workflow Outcome": [],
    "Latest revision?": [],
    "Marked up file?": []
}


def searchForWorkflow(wfReviewsXml, trackingId) -> list[Any]:
    #find the document's workflow reviews, using the tracking id
    wfReviewsXml = [wfxml for wfxml in wfReviewsXml if wfxml.find('DocumentTrackingId').text == trackingId]

    wfReviewsXml = sorted(wfReviewsXml, key=lambda step: (step.find('DateIn').text is None, step.find('DateIn').text)) #ensure comments are sorted by date (earliest to latest)
    return wfReviewsXml

def wf_get_doc_num(docxml, reviewxml) -> str:
    return docxml.find('DocumentNumber').text if docxml is not None else reviewxml.find('DocumentNumber').text

def wf_get_assigned_orgs(reviewxml) -> str:
    assigneesOrgsXML = reviewxml.findall('Assignees/Assignee/OrganizationName')
    return "\n".join(set([cleanOrgName(orgxml.text) for orgxml in assigneesOrgsXML]))

def wf_get_assigned_names(reviewxml) -> str:
    assigneesNamesXML = reviewxml.findall('Assignees/Assignee/Name')
    return "\n".join(set([namexml.text for namexml in assigneesNamesXML]))


def wf_get_step_outcome(reviewxml, stepstatus) -> str:
    stepoutcome = et_findtagtext(reviewxml, 'StepOutcome', is_optional=False)
    # This happens when C-Rejected ends workflows early - the outcome for the other steps is stuck as pending
    if stepoutcome in ["Pending", "Under Review"] and stepstatus == "Completed":
        stepoutcome = "None"

    return stepoutcome

def wf_get_if_latest_rev(docxml, wf_rev) -> bool:
    if not docxml:
        return False
    current_rev = et_findtagtext(docxml, 'Revision', is_optional=False)
    return wf_rev == current_rev

def wf_get_if_markedup_file(docxml, reviewxml) -> bool:
    if not docxml:
        return False

    OGfilename = et_findtagtext(reviewxml, "FileName", is_optional=True)
    OGfilesize = et_findtagtext(reviewxml, "FileSize", is_optional=True)

    currentfilename = et_findtagtext(docxml, "Filename", is_optional=True)
    currentfilesize = et_findtagtext(docxml, "FileSize", is_optional=True)

    return OGfilename != currentfilename or OGfilesize != currentfilesize

def wf_filter(ctx):
    return (
            ctx["stepstatus"] in ["Forecast", "Terminated"]
            or ctx["wfstatus"] == "Terminated"
            or ctx["stepoutcome"] == "None"
            or ctx["Status"] == "No Longer In Use"
    )

def wf_filter_new(wf : Workflow, step : Step, doc : Document) -> bool:
    return (
        step.status in ["Forecast", "Terminated"] or
        step.workflowstatus == "Terminated" or
        step.get_outcome() == "None" or
        doc.status == "No Longer In Use"
    )

COLUMN_MAP = {
    "Document Number": "docnum",
    "Title": "title",
    "Revision": "revision",
    "Created by": "createdby",
    "Workflow Number": "wfnumber",
    "Workflow Status": "wfstatus",
    "Date In": "datein",
    "Step Name": "stepname",
    "Assigned to Org": "assignedtoorg",
    "Step Outcome": "stepoutcome",
    "Date of Comments": "datecompleted",
    "Comments": "comments",
    "Workflow Outcome": "reviewstatus",
    "Latest revision?": "latestrev",
    "Marked up file?": "markedup",
    "To be revised?": "AsBuiltRequired",
    "Tracking ID": "trackingid",
    "Assigned to Name": "assignedtoname",
    "File type": "FileType",
    "Document Status": "Status",
    "Document Type": "Type",
    "Category": "Category"
}

def get_custom_formfields(fieldnames : list[str]) -> list[DocFormField]:
    form_fields : list[str] = []

    for fieldname in fieldnames:
        ff = config.searchForFormField(fieldname)
        if ff:
            form_fields.append(ff)

    return form_fields

def addWorkflowData(wf_reviews_xml, pickle_path : str, existing_workflows : dict[str, Workflow] = None, custom_columns = None, workflow_filter=wf_filter_new) -> dict:
    workflows = create_workflows(custom_columns, wf_reviews_xml, existing_workflows)
    save_workflows(pickle_path, workflows)
    skipcount = 0

    workflow_data = copy.deepcopy(DEFAULT_WORKFLOW_COLUMNS)  # get a copy of the default dict but dont overwrite
    if custom_columns:
        workflow_data.update(copy.deepcopy(custom_columns))

    assert len(workflow_data["Document Number"]) == 0
    for workflow in workflows.values():
        workflow.data_complete = True  #set as all data gathered
        for step in workflow.steps.values():
            doc = step.doc
            if workflow_filter(workflow, step, doc): #skip these
                skipcount += 1
                continue

            if step.doc.number == "DRW-000006":
                print(
                    step.name,
                    step.workflowstatus,
                    step.doc.reviewstatus,
                    step.is_markedupfile()
                )

            context = {
                "Status": doc.status,
                "docnum": doc.number,
                "createdby": doc.createdby,
                "reviewstatus": doc.reviewstatus,
                "Type": doc.doctype,
                "FileType": doc.filetype,
                "title": doc.title,
                "revision": step.current_doc_rev,
                "trackingid": doc.trackingid,
                "wfnumber": workflow.number,
                "wfstatus": step.workflowstatus,
                "datein": step.format_datein(),
                "stepname": step.name,
                "assignedtoorg": step.assigneeorgs,
                "stepstatus": step.status,
                "stepoutcome": step.get_outcome(),
                "datecompleted": step.format_datecompleted(),
                "comments": step.comments,
                "latestrev": step.is_latest(),
                "markedup": step.is_markedupfile(),
                "assignedtoname": step.assigneenames
            }
            for ff in doc.custom_form_fields:
                context[ff.identifier()] = ff.value()

            for export_name in workflow_data:
                workflow_data[export_name].append(context.get(COLUMN_MAP[export_name]))


    config.info("Skipped %d" % skipcount)
    config.debug(str(len(workflow_data["Document Number"])))
    return workflow_data


def create_workflows(custom_columns, wf_reviews_xml, existing_workflows : dict[str, Workflow] = None) -> dict[str, Workflow]:
    returnfields = "trackingid,docno,title,revision,author,reviewstatus,reviewSource,statusid,filename,fileSize,fileType,doctype"
    metadata_call = False

    custom_formfields = []
    if custom_columns:
        custom_formfields = [ff for fieldname in list(custom_columns.keys()) if
                             (ff := config.searchForFormField(COLUMN_MAP[fieldname]))]
        search_names = [ff.search_field() for ff in custom_formfields if ff.search_field()]
        metadata_call = any(not ff.search_field() for ff in custom_formfields)
        if search_names:
            returnfields += ",{}".format(",".join(search_names))

    workflow_data = copy.deepcopy(DEFAULT_WORKFLOW_COLUMNS)  # get a copy of the default dict but dont overwrite
    if custom_columns:
        workflow_data.update(copy.deepcopy(custom_columns))

    assert len(workflow_data["Document Number"]) == 0

    workflows: dict[str, Workflow] = existing_workflows if existing_workflows is not None else {}
    docs: dict[str, Document] = {}

    for workflow in workflows.values():
        for step in workflow.steps.values():
            tracking_id = step.doc.trackingid

            if tracking_id not in docs:
                docs[tracking_id] = step.doc
            else:
                step.doc = docs[tracking_id]

    refreshed_docs = set()
    changed_workflows = set()

    for reviewxml in wf_reviews_xml:
        wf_number = et_findtagtext(reviewxml, "WorkflowNumber", is_optional=False)
        review_id = reviewxml.get("WorkflowId")  # this is the unique ID for each doc step in the
        wf_status = et_findtagtext(reviewxml, "WorkflowStatus")
        docTrackingID = et_findtagtext(reviewxml, 'DocumentTrackingId')

        if docTrackingID not in refreshed_docs:
            docxml = searchForDoc(config, "trackingid:" + docTrackingID, returnfields)

            if docTrackingID in docs:
                docs[docTrackingID].populate_from_workflow(docxml,custom_formfields)
            else:
                docs[docTrackingID] = Document.from_workflow(docxml,docTrackingID,custom_formfields)
            refreshed_docs.add(docTrackingID)

        doc = docs[docTrackingID]

        #no workflow
        if workflows.get(wf_number) is None:
            workflows[wf_number] = Workflow(reviewxml, wf_number, review_id, doc)
        else:
            #existing wf, this step doesnt exist already
            if review_id not in workflows[wf_number].steps:
                workflows[wf_number].add_doc_step(review_id, reviewxml, doc)
            #existing workflow, existing step (from existing_workflows dictionary)
            else:
                workflows[wf_number].update_doc_step(review_id, reviewxml, doc)

        changed_workflows.add(wf_number)

    for wf_number in changed_workflows:
        workflows[wf_number].refresh_workflow_statuses()

    return workflows

#save to pickle
def save_workflows(pickle_path : str, workflows : dict[str, Workflow]):
    with open(pickle_path, "wb") as f:
        pickle.dump(workflows, f)
        config.logger.info("Workflow objects dumped to pickle file")
    f.close()

def load_workflows(pickle_path : str) -> dict[str, Workflow]:
    with open(pickle_path, "rb") as f:
        workflows = pickle.load(f)
    f.close()
    config.logger.info("Loaded workflow objects pickle")
    return workflows


def exportToExcel(fname: str, workflow_data : dict):
    #create sheet to write the project information
    projectinfo = {
        "Project Name": [config.project().projectName()],
        "Date Generated": [datetime.datetime.today().strftime('%d/%m/%Y %H:%M')],
    }
    dataframe = pandas.DataFrame(data=projectinfo)
    if os.path.exists(fname):
        writer = pandas.ExcelWriter(fname, mode='a', engine='openpyxl', if_sheet_exists="replace")
    else:
        writer = pandas.ExcelWriter(fname, mode='w')

    dataframe.to_excel(writer,
           sheet_name="ProjectInfo",
           header= True,
           startrow = 0,
           index=False) #no i col

    # export the comment datas into excel
    dataframe = pandas.DataFrame(data=workflow_data)  # convert into pandas data frame for exporting
    dataframe.drop_duplicates() #remove any duplicates which might have appeared when appending new data to existing
    dataframe.to_excel(writer,
           sheet_name="RawData",
           header= True,
           startrow = 0,
           index=False) #no i col

    writer.close()
    config.info("     Workflow data added to ExportedData.xlsx")

def main(forceAll : bool = True):
    FILEPATH : str = config.project().getWFExportDataLocation()

    workflow_data : dict = {}
    existing_workflows : dict[str, Workflow] = None

    #Import the date the tracker was last ran
    lastrun : datetime.datetime = importLastRun(FILEPATH)
    pickle_path = config.project().getWFPickleLocation()
    if lastrun and forceAll == False:
        lastrun -= datetime.timedelta(hours=0, minutes=15) #go a few minutes earlier to ensure nothing's missed

        try:
            config.info("Getting workflow data between now (%s) and %s" % (datetime.datetime.today().strftime('%d/%m/%Y %H:%M'), datetime.datetime.strftime(lastrun, '%d/%m/%Y %H:%M')))
            params = "&updated_after=" + datetime.datetime.strftime(lastrun, "%Y-%m-%dT%H:%M:%S.%fZ")
            wfNewXML = getWorkflows(config, params)
            existing_workflows = load_workflows(pickle_path)

        except:
            forceAll = True

    if forceAll or not lastrun: #if could not import, run for all
        config.info("Generating a tracker for all documents in " + config.project().projectName())
        # Generate a tracker for ALL documents
        wfNewXML = getAllWorkflows(config)

    if len(wfNewXML) == 0:
        config.warning("No new data found when searching for workflows.")
        #TODO update lastrun date and time to now
        return

    else:
        workflow_data = addWorkflowData(wfNewXML, pickle_path, custom_columns=DEFAULT_WORKFLOW_COLUMNS, existing_workflows=existing_workflows)

    exportToExcel(FILEPATH, workflow_data)

    wfpath = FILEPATH.replace("ExportedData.xlsx", "Workflow Tracker.xlsx")  # get the finalised tracker not the raw export

    return uploadWFTracker(config, wfpath)


def uploadWFTracker(config, filepath, force_upload : bool = False):
    if not force_upload:
        dategen = refreshTracker(filepath)
    else:
        dategen = get_modification_time(filepath)

    if force_upload or dategen:
        docnumber = config.project().getWFTrackerNumber()
        return search_for_tracker(config, filepath, docnumber, dategen)

    else:
        config.logger.warning("Tracker at %s not uploaded." % filepath)
        return False, None