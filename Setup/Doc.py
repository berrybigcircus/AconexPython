import datetime
import os
import re
import time
import webbrowser
from base64 import b64encode
from xml.etree import ElementTree as ET
from xml.etree.ElementTree import Element

import pandas as pd
import requests
from DateTime import DateTime
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter
from requests_toolbelt import MultipartEncoder

from Setup.APIcommon import getPages, postAPIFile, et_findtagtext, session, getAPIResponse, getAPIFile, cleanOrgName
from Setup.Directory import findMailingGroups, addUserIds
from Setup.FormField import AconexFormField, createxmltemplate
from Setup.Mail import openDraftLink

class Document:
    def __init__(self, trackingid):
        self.trackingid : str = trackingid
        self.number : str
        self.title : str
        self.revision : str
        self.status : str
        self.createdby : str
        self.reviewstatus : str
        self.doctype : str
        self.custom_form_fields : list[DocFormField]
        self.filetype : str
        self.filename : str
        self.filesize : str

    @classmethod
    def from_workflow(cls, docxml, trackingid, custom_formfields):
        obj = cls(trackingid)
        if docxml is not None: #docxml could be None if the workflow document is no longer in use
            obj.populate_from_workflow(docxml, custom_formfields)

        else:
            obj.status = "No Longer In Use"

        return obj

    @classmethod
    def from_doc_metadata(cls, full_docxml, trackingid):
        obj = cls(trackingid)
        assert full_docxml is not None
        obj.populate_from_doc_metadata(full_docxml)
        return obj

    def populate_from_doc_metadata(self, full_docxml):
        self.status = et_findtagtext(full_docxml, "DocumentStatus", is_optional=False)
        self.number = et_findtagtext(full_docxml, "DocumentNumber", is_optional=False)
        self.title = et_findtagtext(full_docxml, "Title", is_optional=False)
        self.createdby = cleanOrgName(et_findtagtext(full_docxml, "Author", is_optional=False))
        self.reviewstatus = et_findtagtext(full_docxml, "ReviewStatus", is_optional=True)
        self.doctype = et_findtagtext(full_docxml, "DocumentType", is_optional=False)
        self.filetype = et_findtagtext(full_docxml, "FileType", is_optional=False)
        self.revision = et_findtagtext(full_docxml, 'Revision', is_optional=False) #CURRENT doc revision
        self.filename = et_findtagtext(full_docxml, "Filename", is_optional=True) #current filename
        self.filesize = et_findtagtext(full_docxml, "FileSize", is_optional=True) #current filesize

    def populate_from_workflow(self, docxml, custom_formfields):
        self.status = et_findtagtext(docxml, "DocumentStatus", is_optional=False)
        self.number = et_findtagtext(docxml, "DocumentNumber", is_optional=False)
        self.title = et_findtagtext(docxml, "Title", is_optional=False)
        self.createdby = cleanOrgName(et_findtagtext(docxml, "Author", is_optional=False))
        self.reviewstatus = et_findtagtext(docxml, "ReviewStatus", is_optional=False)
        self.doctype = et_findtagtext(docxml, "DocumentType", is_optional=False)
        self.filetype = et_findtagtext(docxml, "FileType", is_optional=False)
        self.revision = et_findtagtext(docxml, 'Revision', is_optional=False) #CURRENT doc revision
        self.filename = et_findtagtext(docxml, "Filename", is_optional=True) #current filename
        self.filesize = et_findtagtext(docxml, "FileSize", is_optional=True) #current filesize

        self.custom_form_fields = [ff for ff in custom_formfields if ff.identifier != "trackingid"]
        self.populate_form_fields(docxml)

    def populate_form_fields(self, docxml):
        for ff in self.custom_form_fields:
            ff.setValue(et_findtagtext(docxml, ff.identifier(), is_optional=True))

    def print_details(self):
        print("{} {} {} {}".format(self.number, self.title, self.revision, self.createdby))
        [ff.debug() for ff in self.custom_form_fields]


class DocFormField(AconexFormField):
    def __init__(self, label, fid, datatype, mandatorystr, value=None):
        mandatory: bool = False if mandatorystr in ["NOT_MANDATORY", "CONDITIONAL"] else True
        self.search_only : bool = False
        super().__init__(label, fid, datatype, mandatory, value)

    def setSearchable(self, searchfieldxml):
        if len(searchfieldxml) == 1:
            thissearchxml = searchfieldxml[0]
            self.searchfield = et_findtagtext(thissearchxml, "Identifier") #get the returnfield identifer name of this field

            #it is only a search return field if it has the SearchResultField tag and has a sortable attribute
            srfield = thissearchxml.find("Attributes/SearchResultField")
            if srfield is not None:
                sortable =  srfield.get("sortable")
                self.searchable(True)

            assert self.search_field() is not None

        elif len(searchfieldxml) == 0:
            self.searchfield = None
            self.searchable(False)

        else:
            raise ValueError("Multiple matching search fields found for a document field")


def searchForDoc(config, searchTerm : str, returnfields : str, show_doc_history : str = "False") -> Element | None:
    docxml = searchForDocs(config, searchTerm, returnfields, show_doc_history)
    assert (len(docxml)<=1) #allow 0 or 1 results (sometimes there may be 0 if doc is no longer in use)
    if len(docxml) == 0:
        return None
    else:
        return docxml[0]


def searchForDocs(config, searchTerm: str, returnfields: str, show_doc_history : str = "False") -> list[Element] | None:
    parameters = {"search_type": "PAGED",  # PAGED, meaning return results by "pages" of variable size.
                  "return_fields": returnfields,
                  "search_query": searchTerm,
                  "show_document_history": show_doc_history
                  }
    headers = {'Authorization': config.bearer()}
    baseurl = config.projecturl() + "/register"
    docxml = getPages(headers, parameters, baseurl, "searching for documents using term %s" % searchTerm)

    if len(docxml) == 0:
        config.logger.warning("No documents found using search term %s", searchTerm)

    return docxml

def download_document(config, docid, folderpath, filename):
    url = "{}//register/{}".format(config.projecturl(), docid)
    headers = {'Authorization': config.bearer(),
               'Accept-Encoding': "gzip, deflate, sdch"}

    response = getAPIFile(url, headers, " downloading the document", cache=False)
    if response is None:
        return

    cd = response.headers.get("Content-Disposition")
    match = re.search(r'filename="?([^"]+)"?', cd)
    if match:
        extracted_filename = match.group(1)
    else:
        raise AttributeError("Can't find filename in content disposition of downloaded file")

    file_ext = extracted_filename.rsplit(".", 1)[-1].lower()

    if not os.path.exists(folderpath):
        os.makedirs(folderpath)

    folderpath = "{}\\{}.{}".format(folderpath, filename, file_ext)
    if os.path.exists(folderpath): #if filename already exists
        if os.path.getsize(folderpath) == len(response.content):
            config.logger.info("File %s already downloaded" % filename)
            return

    with open(folderpath, mode="wb") as file:
        file.write(response.content)


def getDocumentLink(config, trackingid):
    #docsearchlink = "{env}/hub/i.html?mainTarget=%2FSearchControlledDoc%3FSEARCH_ACTION%3D15%26tab%3D1%26searchMode%3D1%26searchQuery%3Did%3A{docid}".format(env=env, docid=docid)
    docsearchlink = "{env}/ViewDoc?trackingid={tid}&projectid={pid}&cversion=1&tab=0".format(env=config.env(), tid=trackingid, pid=config.project().projectID())
    webbrowser.open(docsearchlink)

#get metadata for one document
def view_doc_metadata(config, docid):
    url = "{}/register/{}/metadata".format(config.projecturl(), docid)
    headers = {'Authorization': config.bearer()}
    response = getAPIResponse(url, headers, "viewing document metadata")
    root = ET.fromstring(response)
    return root

#format the return_field parameter based on the required doc fields
def get_return_doc_fields(config) -> str:
    return "trackingid,"+",".join([df.search_field() for df in config.required_return_doc_fields()])

def search_for_tracker(config, filepath : str, docnumber: str, dategen: str, silent : bool = True) -> bool:
    # check if tracker exists already
    config.logger.info("Searching for %s in doc register" % docnumber)

    #Get the searchable fields and return all of these
    returnfields = ",".join([df.search_field() for df in config.required_return_doc_fields()]) + ",trackingid" #we need to add tracking id because we need it for the link later
    session.cache.clear() #clear before re-searching as if the tracker was just superseded, it will still load an old version
    docxml = searchForDoc(config, "docno:{}".format(docnumber), returnfields)

    url = config.projecturl() + "/register/"
    headers = {'Authorization': config.bearer(),
               'Content-Type': 'multipart/mixed',
               'boundary': 'myboundary'}

    if docxml == None:
        config.logger.error("Tracker not found in register. Please add a placeholder")
        return False

    else:
        config.logger.info("Tracker found in register.")

        docid, xmldata = create_doc_xml(config, dategen, docxml, filepath)

        url += docid + "/supersede"
        response = requests.post(url, headers=headers, data=xmldata)

        if response.status_code != 200:
            config.error("There was an error superseding the tracker. %s" % response.reason)
            errorxml = ET.fromstring(response.text)
            config.debug(response.text)
            if et_findtagtext(errorxml, "ErrorCode", is_optional=True) == "CANNOT_SUPERSEDE_NON_CURRENT_DOCUMENT":
                config.logger.info("Waiting to search again for new tracking id...")
                new_doc_id = docid
                MAX_TRIES : int = 3
                tries = 0
                while new_doc_id == docid and tries < MAX_TRIES:
                    time.sleep(1)
                    session.cache.clear()
                    docxml = searchForDoc(config, "docno:{}".format(docnumber), returnfields)
                    new_doc_id = docxml.attrib["DocumentId"]
                    tries +=1

                if new_doc_id != docid:
                    url = config.projecturl() + "/register/" + new_doc_id + "/supersede"
                    response = requests.post(url, headers=headers, data=xmldata)

                else:
                    config.logger.error("Failed to supersede")

            if response.status_code != 200:
                return False

        config.logger.info("Tracker superseded")

        if not silent:
            trackingid = docxml.find("TrackingId").text
            getDocumentLink(config, trackingid)
            newdocid = et_findtagtext(ET.fromstring(response.text), "RegisterDocumentResult")
            registerTransmittal(config, newdocid)

        return True


def create_doc_xml(config, dategen: str, docxml: Element[str], filepath: str) -> tuple[
    str, str | None]:
    filename = filepath.split("\\")[-1]
    doctemplatexml = createxmltemplate('Document', config.mandatory_doc_fields())
    root = doctemplatexml.getroot()
    for elem in root:
        existingval = docxml.find(elem.tag)
        if existingval is not None:
            elem.text = existingval.text

    docid = docxml.attrib.pop('DocumentId')

    doctemplatexml.find('Revision').text = datetime.datetime.now().strftime("%Y/%m/%d")
    doctemplatexml.find('HasFile').text = "true"
    dn = doctemplatexml.find('DocumentNumber')
    root.remove(dn) #document number not required in the request

    # Type and Status is a required field but a list docs search only returns the name of the doc type, not the IDs
    doctypename = docxml.find('DocumentType').text
    doctypeid = config.docTypes()[doctypename]
    assert doctypeid is not None
    typeidxml = doctemplatexml.find('DocumentTypeId')
    typeidxml.text = doctypeid

    statusname = docxml.find('DocumentStatus').text
    docstatusid = config.docStatuses()[statusname]
    assert docstatusid is not None
    statusidxml = doctemplatexml.find('DocumentStatusId')
    statusidxml.text = docstatusid

    if config.searchForFormField('Milestone Date'):
        mdate = ET.Element('MilestoneDate')
        mdate.text = str(datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        doctemplatexml.getroot().append(mdate)

    if not doctemplatexml.find('Comments'):
        commentsEl = ET.Element('Comments')

        doctemplatexml.getroot().append(commentsEl)

    doctemplatexml.find('Comments').text = "1 Design Information\n" + dategen
    xmldata = "--myboundary\n\n" + ET.tostring(root,
                                               encoding='unicode') + "\n--myboundary\n\nX-Filename: " + filename + "\n\n"

    with open(filepath, "rb") as f:  # read bytes of file
        encoded = b64encode(f.read())
        encStr = encoded.decode("utf-8")
        xmldata = xmldata + encStr + "\n\n--myboundary--"

    f.close()
    return docid, xmldata

#TODO
def registerTransmittal(config, docid: str):
    headers = {'Authorization': config.bearer(),
               'Content-Type': 'multipart/mixed',
               'boundary': 'myboundary'}

    url = config.projecturl() + "/mail?is_draft=true"

    mailtemplatexml = createxmltemplate('Mail', config.mandatorymailfields())
    root = mailtemplatexml.getroot()

    transmittalmt = list(filter(lambda mt: mt.typename()=="Transmittal", config.mailtypes()))[0]

    root.find('MailTypeId').text = transmittalmt.corrtypeid()
    root.find('MailSubject').text = "Latest RFI Tracker"
    root.find('TotalAttachmentCount').text = "1"
    root.find('RichMailText').text = "true"

    mbody = ET.Element("MailBody")
    mbody.text = "."
    root.append(mbody)

    adid = ET.Element("AttachedDocId")
    adid.text = docid
    root.append(adid)

    #register it as coming from NM
    fromid = ET.Element('FromUserId')
    fromid.text = config.project().getMyUserID()
    root.append(fromid)

    #Set 'reason for issue' to issued for info
    reasonforissue = ET.Element('ReasonForIssue')
    reasonforissue.text = "4"
    root.append(reasonforissue)

    #Get the list of user IDS to send this transmittal to, based on people in the configured mailing groups
    mgroups : list [str] = config.project().getDistributeMGs()
    _, userIds = findMailingGroups(config, mgroups)
    touserid = root.find('ToUserId')
    root.remove(touserid)
    addUserIds(root,'ToUserId', userIds)
    ET.indent(root, space="", level=0)

    xmldata = ("--myboundary\nContent-Type: application/vnd.aconex.mail.v3+xml\n\n" +
               ET.tostring(root, encoding='unicode') + "\n--myboundary\n\nX-DocumentId: " + docid + "\n\n--myboundary--")

    response = requests.post(url, headers=headers, data=xmldata)

    if response.status_code != 200:
        config.error("There was an error transmitting the file. %s" % response.reason)
        print(response.text)
        exit()

    config.logger.info("Transmittal drafted")
    draftedMailId = ET.fromstring(response.text.strip()).find('NewMailId').text
    draftMailURL = config.env() + "/rsrc/20250422.1347/en_AU_DOC/mail/view/i.html#/" + config.project().projectID() + "/" + draftedMailId

    openDraftLink(config, response.text)
    #sendDraft(draftMailURL) TODO

#Some field names are different between List Documents/Document Metadata and the Register/Supersede document xml
DOC_REGXMLMAP = {
    "AccessList" : "ConfidentialUserAccessList"
}
def map_regxml(list_doc_name : str) -> str:
    if DOC_REGXMLMAP.get(list_doc_name) is None:
        return list_doc_name
    else:
        return DOC_REGXMLMAP[list_doc_name]

#Restore a list of documents modified on the inputted date/time to the previous version - restore all doc field values
#This cannot edit the document number as the number cannot be passed as a field to supersede
#This will create a new version number
#TODO - add file reversions
def revert_docs(config: Config, date_of_modifications: DateTime):
    searchterm = "registered:{}".format(date_of_modifications.strftime("%Y%m%d"))
    formatted_time = date_of_modifications.strftime("%Y-%m-%dT%H:%M") #this is used to check the modifications match the exact time inputted

    return_fields = "docno,title,doctype,trackingid,revision,registered,versionnumber"
    docsxml = searchForDocs(config, searchterm, return_fields, show_doc_history="False")
    rollback_export = []
    proposed_rollback_xml : dict[str, ET.Element] = {}

    for docxml in docsxml:
        date_modified = et_findtagtext(docxml, "DateModified")
        if formatted_time in date_modified:
            docid = docxml.attrib["DocumentId"]
            currentversionnum = int(et_findtagtext(docxml, "VersionNumber", False))
            previousversion : int = currentversionnum - 1
            trackingid = et_findtagtext(docxml, "TrackingId", False)

            #get all versions of this document
            searchterm = "trackingid:{}".format(trackingid)
            docsxml = searchForDocs(config, searchterm, return_fields, show_doc_history="True")

            lastversionsxml = []
            while len(lastversionsxml) == 0:
                lastversionsxml = [docxml for docxml in docsxml if et_findtagtext(docxml, "VersionNumber", False) == str(previousversion)]
                previousversion -= 1 #sometimes the previous version was from someone else, or confidential, so this will go back another version if the search finds nothing
            assert len(lastversionsxml) == 1
            previousversion += 1
            previousversionxml = lastversionsxml[0]
            previous_docid = previousversionxml.attrib["DocumentId"]
            previousversionxml = view_doc_metadata(config, previous_docid) #get all the fields for this document so we can populate it

            current_docnum = et_findtagtext(docxml, "DocumentNumber")
            previous_docnum = et_findtagtext(previousversionxml, "DocumentNumber")
            if current_docnum != previous_docnum:
                config.logger.warning( "Cannot revert document number change from %s to %s" % (previous_docnum, current_docnum))


            prev_doctype = et_findtagtext(previousversionxml, "DocumentType", True)
            doctemplatexml = createxmltemplate("Document", config.get_creatable_doc_fields_for_type(prev_doctype))
            root = doctemplatexml.getroot()
            for elem in list(root):
                existingval = et_findtagtext(previousversionxml, map_regxml(elem.tag), is_optional=True)
                if existingval != "":
                    elem.text = existingval

                else:
                    root.remove(elem)

            dn = doctemplatexml.find('DocumentNumber')
            root.remove(dn)  # document number not required in the request

            docstatusid = config.docStatuses()[et_findtagtext(previousversionxml, "DocumentStatus")]
            ET.SubElement(root, "DocumentStatusId").text = str(docstatusid)

            has_file = root.find("HasFile")
            if has_file is None:
                has_file = ET.SubElement(root, "HasFile")
            has_file.text = "false"

            doctypeid = config.docTypes()[et_findtagtext(previousversionxml, 'DocumentType')]
            ET.SubElement(root,'DocumentTypeId').text = doctypeid

            xml_data = ET.tostring(root, encoding="utf-8")
            proposed_rollback_xml[docid] = xml_data

            rollback_export.append({
                "Document Number": dn.text,
                "Title": et_findtagtext(previousversionxml, "Title"),
                "Document ID": docid,
                "Tracking ID": trackingid,
                "Date Modified": date_modified,
                "Change": get_document_changes(config, view_doc_metadata(config, docid), xml_data)
            })

    df = pd.DataFrame(rollback_export)

    writer = pd.ExcelWriter("Aconex_Status_Rollback_DryRun.xlsx", engine="openpyxl")
    df.to_excel(writer,index=False,sheet_name="Rollback")
    ws = writer.sheets["Rollback"]
    widths = {
        "Document Number": 40,
        "Title": 50,
        "Document ID": 25,
        "Tracking ID": 25,
        "Date Modified": 25,
        "Change": 60
    }
    for col_idx, column_name in enumerate(df.columns, start=1):
        letter = get_column_letter(col_idx)
        ws.column_dimensions[letter].width = widths.get(column_name, 20)

        # Wrap text in every cell
        for row in ws.iter_rows(
            min_col=col_idx,
            max_col=col_idx,
            min_row=2
        ):
            row[0].alignment = Alignment(
                wrap_text=True,
                vertical="top"
            )

    writer.close()
    input_continue : str = input("Rollback export generated. Please check file and confirm reversions are correct. Continue? (Y/N):")

    if input_continue.upper() == "Y":
        for docid, xml_data in proposed_rollback_xml:
            multipart = MultipartEncoder(
                fields={
                    "xml": (
                        "document.xml",
                        xml_data,
                        "application/xml"
                    )
                }
            )
            url = "{}/register/{}/supersede".format(config.projecturl(), docid)
            headers = {'Authorization': config.bearer(),
                       'Content-Type': multipart.content_type}

            response = requests.post(url, headers=headers, data=multipart) #update document
            config.logger.debug("%s : %s" % (docid, response.status_code))

        config.logger.info("Documents updated.")


def get_document_changes(config, current_xml, new_xml) -> str:
    root = ET.fromstring(new_xml)
    changes = []
    for elem in root:
        field = elem.tag
        if field == "HasFile":
            continue
        elif field == "DocumentStatusId":
            old_value = et_findtagtext(current_xml, "DocumentStatus", True)
            changed_value = config.get_slID_name("Status", elem.text)
        elif field == "DocumentTypeId":
            old_value = et_findtagtext(current_xml, "DocumentType", True)
            changed_value = config.get_slID_name("Type", elem.text)
        else:
            changed_value = elem.text
            old_value = et_findtagtext(current_xml,map_regxml(field),is_optional=True)

        changed_value = '(Blank)' if changed_value == "" else changed_value
        old_value = '(Blank)' if old_value == "" else old_value

        if changed_value != old_value:
            changes.append(
                f"{field}: {old_value} reverted to {changed_value}"
            )

    return "\n".join(changes)
