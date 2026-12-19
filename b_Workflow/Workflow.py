from datetime import datetime
from xml.etree import ElementTree as ET

import DateTime

from Setup.APIcommon import et_findtagtext, cleanOrgName, convert_dtstr_to_str, convert_datetime_to_str, \
    convert_str_to_DateTime
from Setup.Doc import Document

#aconex workflow
class Workflow:
    def __init__(self, reviewxml, wf_number, step_id, doc_trackingID, docxml, custom_formfields):
        self.number : str = wf_number
        self.name : str = et_findtagtext(reviewxml, "WorkflowName")

        self.docs : dict[str, Document] = {}
        self.steps : dict[str, Step] = {}
        self.add_doc_step(step_id, reviewxml, doc_trackingID, docxml, custom_formfields)

        self.data_complete : bool = False

    def add_doc_step(self, review_id, reviewxml, doc_trackingID, docxml, custom_formfields):
        if doc_trackingID not in self.docs:
            self.docs[doc_trackingID] = Document.from_workflow(docxml, doc_trackingID, custom_formfields)

        self.steps[review_id] = Step(reviewxml, self.docs[doc_trackingID])



    def print_details(self):
        print("{}: {} ({})".format(self.number, self.name, self.status))
        [doc.print_details() for doc in self.docs.values()]
        [step.print_details() for step in self.steps.values()]



#the document step that makes up a workflow
class Step:
    def __init__(self, reviewxml, document : Document):
        self.name : str = et_findtagtext(reviewxml, "StepName")
        self.outcome : str = et_findtagtext(reviewxml, "StepOutcome")
        self.status : str = et_findtagtext(reviewxml, "StepStatus")
        self.workflowstatus : str = et_findtagtext(reviewxml, "WorkflowStatus", is_optional=False)
        self.datein : datetime = convert_str_to_DateTime(et_findtagtext(reviewxml, "DateIn", is_optional=False))
        self.datecompleted : datetime = convert_str_to_DateTime(et_findtagtext(reviewxml, "DateCompleted", is_optional=False))
        self.comments = et_findtagtext(reviewxml, "Comments", is_optional=True)

        assigneesOrgsXML = reviewxml.findall('Assignees/Assignee/OrganizationName')
        assigneesNamesXML = reviewxml.findall('Assignees/Assignee/Name')

        self.assigneenames : str = "\n".join(set([namexml.text for namexml in assigneesNamesXML]))
        self.assigneeorgs : str = "\n".join(set([cleanOrgName(orgxml.text) for orgxml in assigneesOrgsXML]))

        self.doc = document #The document this step is for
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