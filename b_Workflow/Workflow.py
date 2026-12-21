from datetime import datetime
from xml.etree import ElementTree as ET, ElementTree as ElTree
from xml.etree.ElementTree import Element

import DateTime

from Setup.APIcommon import et_findtagtext, cleanOrgName, convert_dtstr_to_str, convert_datetime_to_str, \
    convert_str_to_DateTime, getAPIResponse
from Setup.Doc import Document
from Setup.config import config


#aconex workflow
class Workflow:
    def __init__(self, reviewxml, wf_number, step_id, doc : Document):
        self.number : str = wf_number
        self.name : str = et_findtagtext(reviewxml, "WorkflowName")

        self.steps : dict[str, Step] = {}
        self.add_doc_step(step_id, reviewxml, doc)

        self.data_complete : bool = False

    def add_doc_step(self, review_id, reviewxml, doc : Document):
        step = Step(reviewxml, doc)
        self.steps[review_id] = step


    #update an existing step
    def update_doc_step(self, review_id, reviewxml, doc : Document):
        step = self.steps.get(review_id)

        step.update_from_xml(reviewxml)
        step.doc = doc

        # propagate the workflow status to all steps
        for other_step in self.steps.values():
            if other_step == step: continue
            if other_step.doc.trackingid == doc.trackingid:
                other_step.workflowstatus = step.workflowstatus

    #manually refresh rather than making additional API calls, needed when making filtered updated_after get requests
    def refresh_workflow_statuses(self):
        docs = {}

        for step in self.steps.values():
            tracking_id = step.doc.trackingid
            docs.setdefault(tracking_id, []).append(step)

        for steps in docs.values():
            if any(step.status == "Terminated" for step in steps):
                status = "Terminated"

            elif all(step.status in ("Completed", "Skipped") for step in steps):
                status = "Completed"

            elif any(step.get_outcome() == "Pending" for step in steps):
                status = "In Progress"

            else:
                status = "In Progress"

            for step in steps:
                step.workflowstatus = status

    def print_details(self):
        print("{}: {}".format(self.number, self.name))
        for step in self.steps.values():
            step.print_details()



        #the document step that makes up a workflow
class Step:
    name: str
    status: str
    workflowstatus: str
    datein: datetime
    datecompleted: datetime
    assigneenames : str
    assigneeorgs : str
    current_doc_rev : str
    current_filename : str
    current_filesize : str

    def __init__(self, reviewxml, document : Document):
        self.doc = document
        self.update_from_xml(reviewxml)

    def update_from_xml(self, reviewxml):
        self.name = et_findtagtext(reviewxml, "StepName")
        self.outcome = et_findtagtext(reviewxml, "StepOutcome")
        self.status = et_findtagtext(reviewxml, "StepStatus")
        self.workflowstatus = et_findtagtext(reviewxml, "WorkflowStatus", is_optional=False)
        self.datein = convert_str_to_DateTime(et_findtagtext(reviewxml, "DateIn", is_optional=False))
        self.datecompleted: datetime = convert_str_to_DateTime(et_findtagtext(reviewxml, "DateCompleted", is_optional=False))
        self.comments = et_findtagtext(reviewxml, "Comments", is_optional=True)

        assigneesOrgsXML = reviewxml.findall('Assignees/Assignee/OrganizationName')
        assigneesNamesXML = reviewxml.findall('Assignees/Assignee/Name')

        self.assigneenames: str = "\n".join(set([namexml.text for namexml in assigneesNamesXML]))
        self.assigneeorgs: str = "\n".join(set([cleanOrgName(orgxml.text) for orgxml in assigneesOrgsXML]))

        self.current_doc_rev = et_findtagtext(reviewxml, "DocumentRevision")
        self.current_filename = et_findtagtext(reviewxml, "FileName", is_optional=True)
        self.current_filesize = et_findtagtext(reviewxml, "FileSize", is_optional=True)

    def format_datein(self) -> str:
        return convert_datetime_to_str(self.datein, "%d/%m/%Y %H:%M:%S")

    def format_datecompleted(self) -> str:
        return convert_datetime_to_str(self.datecompleted, "%d/%m/%Y %H:%M:%S")

    def get_outcome(self) -> str:
        # This happens when C-Rejected ends workflows early - the outcome for the other steps is stuck as pending
        if self.outcome in ["Pending", "Under Review"] and self.status == "Completed":
            self.outcome = "None"

        return self.outcome

    def is_latest(self) -> bool:
        return self.current_doc_rev == self.doc.revision

    def is_markedupfile(self) -> bool:
        #TODO - this isnt always reliable
        return self.doc.filename != self.current_filename or self.current_filesize != self.doc.filesize

    def print_details(self):
        print("{}: {} ({})".format(self.name, self.outcome, self.status))
        self.doc.print_details()


def getAllWorkflows(config : Config) -> list[Element]:
    return getWorkflows(config, params = "")


def getWorkflows(config, params : str) -> list[Element]:
    headers = {'Authorization': config.bearer()}
    url = config.projecturl() + "/workflows?page_size=100000" + params #can you believe it will let you do 100,000 page size, DOUBT - watch this break
    xml = getAPIResponse(url, headers, "getting workflow information", clear_cache=True) #initial call
    totalPages : int = int(ElTree.fromstring(xml.strip()).get('TotalPages'))
    int(ElTree.fromstring(xml.strip()).get('TotalResults'))

    wfReviewsXml = ElTree.fromstring(xml)

    currentPageNum = 1
    while currentPageNum < totalPages:
        url = config.projecturl() + "/workflows?page_size=100000&page_number=" + str(currentPageNum)
        xml = getAPIResponse(url, headers, "getting workflow information (page = %d)" % currentPageNum)
        wfReviewsXml.extend(ElTree.fromstring(xml))

        currentPageNum += 1

    wfReviewsXml = sorted(wfReviewsXml.findall('SearchResults/Workflow'), key=lambda step: step.find('DocumentNumber').text)
    config.debug(str(len(wfReviewsXml)))
    return wfReviewsXml
