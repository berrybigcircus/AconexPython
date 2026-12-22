import datetime
import logging
import os
import pathlib
import sys
import time

from Setup import FormField

if sys.platform == "win32":
    import pywintypes

from Setup.APIcommon import getAPIResponse, et_findtagtext
from Setup.Doc import DocFormField
from Setup.Mail import AconexMailType, MailFormField
from Setup.Project import Project, projectSelection
from xml.etree import ElementTree as ET

FOLDERPATH = str(pathlib.Path(__file__).parent.resolve())
def createlogger():
    lformat = logging.Formatter(fmt="{asctime}: {levelname}: {message}", style="{", datefmt="%Y-%m-%d %H:%M")

    logger: logging.Logger = logging.getLogger('aconexlogger')
    logger.setLevel(logging.DEBUG)

    #write to file unlesss CI
    if not os.getenv("CI"):
        logpath = FOLDERPATH + "/Logs/debug.log"
        mode = "a" if os.path.exists(logpath) else "w"
        file_handler = logging.FileHandler(filename=FOLDERPATH + "/Logs/debug.log", mode=mode, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(lformat)
        logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_handler.setFormatter(lformat)


    logger.addHandler(console_handler)
    return logger

class Config:
    def __init__(self):
        self.BEARER: str
        self.ACONEXENV: str
        self.TOKEN: str
        self.EApass : str = None
        self.logger: logging.Logger = createlogger()
        self.PROJECT : Project = None
        self.PROJECTNAME : str
        self.PROJECTURL : str
        self.FIELDURL : str

        self.folderroot = str(pathlib.Path(__file__).parents[1].resolve())

        self.MAILFIELDS : list[MailFormField] = None #the entire mail schema for creating a new mail
        self.MAILTYPES: list[(bool, AconexMailType)] = None  # bool = True if you can start a thread with the mail type
        self.CREATEMAILTYPES: list[AconexMailType] = None

        self.DOCFIELDS : list[DocFormField] = None
        self.DOCSTATUSES : dict = None
        self.DOCTYPES : dict = None

    def reset(self):
        self.BEARER: str = None
        self.ACONEXENV: str  = None
        self.TOKEN: str = None
        self.EApass: str = None
        self.PROJECT : Project = None
        self.PROJECTNAME : str = None
        self.PROJECTURL : str = None
        self.FIELDURL : str = None

        self.MAILFIELDS : list[MailFormField] = None #the entire mail schema for creating a new mail
        self.MAILTYPES: list[(bool, AconexMailType)] = None  # bool = True if you can start a thread with the mail type
        self.CREATEMAILTYPES: list[AconexMailType] = None

        self.DOCFIELDS : list[DocFormField] = None
        self.DOCSTATUSES : dict = None
        self.DOCTYPES : dict = None

    def create(self, passedBearer, env,  debug=[], token=None):
        self.BEARER = passedBearer
        self.ACONEXENV = env
        self.TOKEN = token

        if debug is None:  # if none, then assume no project is required
            self.PROJECT = None
            self.PROJECTURL = None
            self.FIELDURL = None
        else:
            self.PROJECT = projectSelection(debug)
            self.PROJECTNAME = self.PROJECT.projectName()
            self.PROJECTURL = self.ACONEXENV + "/api/projects/" + self.PROJECT.projectID()  # url of the chosen project (using project id)
            self.FIELDURL = self.ACONEXENV + "/field-management/api/" #field urls are structured different to the others

    def setPass(self, spass: str):
        self.EApass = spass

    def getPass(self):
        return self.EApass

    def projectname(self) -> str:
        return self.PROJECTNAME

    def projecturl(self) -> str:
        return self.PROJECTURL

    def fieldurl(self):
        return self.FIELDURL

    #Logger overriding functions
    def info(self, msg : str):
        if self.logger:
            self.logger.info(msg)

    def warning(self, msg : str):
        if self.logger:
            self.logger.warning(msg)

    def error(self, msg : str):
        if self.logger:
            self.logger.error(msg)

    def debug(self, msg : str):
        if self.logger:
            self.logger.debug(msg)

    def project(self) -> Project:
        return self.PROJECT

    def bearer(self) -> str:
        return self.BEARER

    def env(self) -> str:
        return self.ACONEXENV

    def token(self) -> str:
        return self.TOKEN

    def getOutlookLastRanLocation(self) -> str:
        return "{}\\Setup\\outlookLastRan.txt".format(self.folderroot)

    def getOrgCSVLocation(self) -> str:
        return r"C:\Users\nicole.millinship\OneDrive - Henry Brothers Ltd\CLP - Docs\General\#Other Files\Aconex\OrgAdminList.csv"

    def getNUTrackerLocation(self) -> str:
        return r"C:\Users\nicole.millinship\OneDrive - Henry Brothers Ltd\CLP - Docs\General\#Other Files\Aconex\Aconex New Users Tracker.xlsm"

    def mailtypes(self) -> list[AconexMailType]:
        if not self.MAILTYPES:
            initialmailtypes : list[(bool,AconexMailType)] = list(map(lambda e: (True, e), self.create_mailtypes()))
            headers = {'Authorization': self.bearer(),
                       'Accept': 'application/vnd.aconex.mail.v2+xml'}

            # Because the create mail schema doesnt include all the reply types, the search schema has corrtypeid, and the list of valid IDs/Type Names
            url = self.projecturl() + "/mail/schema/search"
            xml = getAPIResponse(url=url, headers=headers,
                                 explanation="getting the mail search schema for the project.")

            mtfXML = ET.fromstring(xml.strip()).find(
                "./MultiValueSchemaField/./[Identifier='corrtypeid']")  # find the field for mail types
            mailTypesXML: set[ET.Element] = set(mtfXML.findall("SchemaValues/SchemaValue"))

            createmailtypesIDS = [mt.corrtypeid() for mt in self.create_mailtypes()]
            newmailtypesXML = set(filter(lambda elem: elem.find('Id').text not in createmailtypesIDS, mailTypesXML))

            self.MAILTYPES = initialmailtypes + list(map(lambda e: (False, e), self.getMailTypes(newmailtypesXML)))

        return list(zip(*self.MAILTYPES))[1]

    def mailschema(self):
        headers = {'Authorization': self.bearer(),
                   'Accept': 'application/vnd.aconex.mail.v2+xml'}

        url = self.projecturl() + "/mail/schema/creation"
        xml = getAPIResponse(url=url, headers=headers,
                             explanation="getting the mail creation schema for the project.")

        schemaxml = ET.fromstring(xml.strip())
        root = ET.ElementTree(schemaxml).getroot()

        self.MAILFIELDS = []

        for fieldxml in root:
            if fieldxml.tag == "MailTypes":
                continue
            label = fieldxml.find('FieldName').text
            fid = fieldxml.find('Identifier').text
            dt = fieldxml.find('DataType').text
            mandatorystr = fieldxml.find('Attributes/EntityField').attrib['MandatoryStatus']
            mailfield = MailFormField(label, fid, dt, mandatorystr)
            schemavals = fieldxml.findall("SchemaValues/SchemaValue")
            if schemavals:
                mailfield.setSelectionList(schemavals)

            if fid == "MailTypeId":
                mailTypesXML: set[ET.Element] = set(schemavals)
                self.CREATEMAILTYPES = list(self.getMailTypes(mailTypesXML))

            self.MAILFIELDS.append(mailfield)

    def mailfields(self):
        if not self.MAILFIELDS:
            self.mailschema()

        return self.MAILFIELDS

    def mandatorymailfields(self) -> list[MailFormField]:
        return list(filter(lambda mf: mf.isMandatory(), self.mailfields()))

    def create_mailtypes(self) -> list[AconexMailType]:
        if not self.CREATEMAILTYPES:
            self.mailschema()

        return self.CREATEMAILTYPES


    def getMailTypes(self, mailTypesXML : set[ET.Element]) -> set[AconexMailType]:
        mail_types : set[AconexMailType] = set()

        for elem in mailTypesXML:
            typeName = elem.find('Value').text
            if typeName != "Email":
                m = AconexMailType(typeID=elem.find('Id').text, typeName=typeName, config=self)
                mail_types.add(m)

                #TODO - this will only work for create mail schemas, only create mail schema has the link to the form fields
                ffLink = elem.find(
                    'Links/Link')  # link to api request that will give you the details for the form fields for that mail type
                if ffLink is not None:
                    m.getFormFields(ffLink.get('href'))

        return mail_types

    def docfields(self):
        if not self.DOCFIELDS:
            self.DOCFIELDS = []
            url = config.projecturl() + "/register/schema"
            headers = {'Authorization': self.bearer()}

            schemaxml = getAPIResponse(url=url, headers=headers,
                                 explanation="getting the document schema for the project.")

            #this is the list of fields to create / revise a document
            creationxml = ET.fromstring(schemaxml.strip()).findall("./EntityCreationSchemaFields/")

            #this is the list of fields that can be searched on
            searchxml = ET.fromstring(schemaxml.strip()).findall("./SearchSchemaFields/")

            for creationfieldxml in creationxml:
                label = et_findtagtext(creationfieldxml, "FieldName")
                fid = et_findtagtext(creationfieldxml, "Identifier")
                dt = et_findtagtext(creationfieldxml, "DataType")

                mandatorystr = creationfieldxml.find('Attributes/EntityField').attrib['MandatoryStatus']

                docfield = DocFormField(label, fid, dt, mandatorystr)
                mname = et_findtagtext(creationfieldxml, "ModifiedFieldName", is_optional=True)
                docfield.modifiedname = mname if mname else None

                searchequiv = list(filter(lambda sf : sf.find('FieldName').text == label, searchxml))
                docfield.setSearchable(searchequiv)

                schemavals = creationfieldxml.findall("SchemaValues/SchemaValue")
                if schemavals:
                    docfield.setSelectionList(schemavals)

                docfield.creation_field = True
                self.DOCFIELDS.append(docfield)

            #store the list of searchable fields that you dont use when creating a document, e.g. tracking id
            search_onlyxml = list(filter(lambda sf : sf.find('FieldName').text not in [df.label() for df in self.DOCFIELDS], searchxml))

            for searchfieldxml in search_onlyxml:
                label = searchfieldxml.find('FieldName').text
                fid = searchfieldxml.find('Identifier').text
                dt = searchfieldxml.find('DataType').text
                docfield = DocFormField(label, fid, dt, "NOT_MANDATORY")
                docfield.searchfield = fid
                docfield.searchable(True)
                docfield.search_only = True

                schemavals = searchfieldxml.findall("SchemaValues/SchemaValue")
                if schemavals:
                    docfield.setSelectionList(schemavals)

                docfield.creation_field = False
                self.DOCFIELDS.append(docfield)


        return self.DOCFIELDS

    def searchForFormField(self, fieldname) -> DocFormField:
        ffs = [df for df in self.docfields() if fieldname in (df.label(), df.identifier(), df.modifiedname)]

        if ffs:
            return ffs[0]

        else:
            config.logger.warning("No form field found called %s" % fieldname)
            return None

    #TODO make it so it doesnt call this every time
    def get_doctype_project_fields(self, doctypename: str) -> list[FormField]:
        doctypeid = self.docTypes().get(doctypename)
        assert doctypeid, "No document type found for %s" % doctypename
        #View Document Type Schema
        url = "{}/projectfields/documenttype/{}".format(config.projecturl(), doctypeid)
        headers = {'Authorization': self.bearer(),
                   'Accept': 'application/vnd.aconex.document.v2+xml'}
        xml = getAPIResponse(url=url, headers=headers,
                                   explanation="getting the document type schema for %s." % doctypename)

        projectfieldsxml = ET.fromstring(xml.strip()).findall("ProjectField")
        projectfields = []
        for projectfieldxml in projectfieldsxml:
            label = et_findtagtext(projectfieldxml, "Label")
            fid = projectfieldxml.attrib["identifier"]
            dt = projectfieldxml.attrib["type"]
            mandatory = projectfieldxml.attrib["mandatory"]
            docfield = DocFormField(label, fid, dt, mandatory)
            docfield.creation_field = True
            projectfields.append(docfield)

        return projectfields


    def mandatory_doc_fields(self) -> list[DocFormField]:
        return list(filter(lambda df: df.isMandatory(), self.docfields()))

    def get_mandatory_doc_fields_for_type(self, doctypename : str) -> list[DocFormField]:
        mdocfields = self.mandatory_doc_fields()
        # there may be mandatory project fields for this doc type
        mprojectfields = list(filter(lambda df: df.isMandatory(), self.get_doctype_project_fields(doctypename)))
        return mdocfields + mprojectfields

    #these are ones you can use in RegisterDocument or SupersedeDocument
    def get_creatable_doc_fields_for_type(self, doctypename : str) -> list[DocFormField]:
        docfields = list(filter(lambda df: df.creation_field, self.docfields()))
        projectfields = list(filter(lambda df: df.creation_field, self.get_doctype_project_fields(doctypename)))
        return docfields + projectfields

    #these are only the ones that can be returned by list documents
    def return_doc_fields(self) -> list[DocFormField]:
        return list(filter(lambda df: df.isSearchable(), self.docfields()))

    #these are the ones that can be returned, and that must go into the register doc xml
    def required_return_doc_fields(self) -> list[DocFormField]:
        return list(filter(lambda df: df.isSearchable() and df.isMandatory(), self.docfields()))

    def select_list_doc_fields(self) -> list[DocFormField]:
        return list(filter(lambda df: df.datatype() in ["LIST", "LIST_WITH_CODES"], self.docfields()))

    def formfieldidsandvals(self, fieldname) -> dict:
        formfield: DocFormField = self.searchForFormField(fieldname)

        if not formfield: raise ValueError("No form field found called %s" % fieldname)
        if not formfield.selectionList: raise ValueError("Form field %s does not have a list of values" % fieldname)
        tempdict = formfield.selectionList.dict_val_to_id()
        return tempdict

    def docStatuses(self) -> dict:
        if not self.DOCSTATUSES:
            self.DOCSTATUSES = self.formfieldidsandvals(fieldname='Status')

        return self.DOCSTATUSES

    def docTypes(self) -> dict:
        if not self.DOCTYPES:
            self.DOCTYPES = self.formfieldidsandvals(fieldname = 'Type')

        return self.DOCTYPES

    def get_slID_name(self, fieldname, fid):
        formfield = self.searchForFormField(fieldname)
        docfield_dict = formfield.selectionList.dict_id_to_val()

        return docfield_dict.get(fid)



config : Config = Config()

def init(passedBearer, env,  debug=[], token=None):
    global config

    if not config:
        config = Config()
        config.create(passedBearer, env, debug, token)
        config.info("Configured.")

    #init may be run more than once so re-create
    else:
        config.reset()
        config.create(passedBearer, env, debug, token)

#get datetime a file was modified
def get_modification_time(filepath) -> str:
    modification_time = os.path.getmtime(filepath)
    readable_time = datetime.datetime.fromtimestamp(modification_time).strftime('%Y/%m/%d %H:%M')
    return readable_time

def refreshTracker(filepath, accept_time_diff : bool = False) -> str:
    MAX_RETRIES = 3
    import win32com.client

    wb: object


    # Check if the date generated timestamp has changed (proves it refreshed)


    attempt = 1
    for attempt in range(1, MAX_RETRIES+1):
        xlapp = win32com.client.DispatchEx("Excel.Application")

        xlapp.DisplayAlerts = False
        xlapp.AskToUpdateLinks = False
        xlapp.EnableEvents = False
        xlapp.Visible = True
        try:
            wb = xlapp.Workbooks.Open(filepath)
        except pywintypes.com_error:
            config.logger.error("Workbook %s not found" % filepath)
            xlapp.Quit()
            del xlapp
            return None
        sheet = wb.Sheets("RawData")
        original_dategen = sheet.Range("B2").Value


        config.logger.info("Attempt %d" % attempt)
        time.sleep(3)
        CONN_RETRIES = 10

        for conn in wb.Connections:
            try:
                conn.OLEDBConnection.BackgroundQuery = False
            except:
                pass

        for _ in range(CONN_RETRIES):
            try:
                wb.RefreshAll()

                break
            except pywintypes.com_error:
                time.sleep(2)

        while True:
            refreshing = False
            for conn in wb.Connections:
                try:
                    if conn.OLEDBConnection.Refreshing:
                        refreshing = True
                except:
                    pass
            if not refreshing:
                break
            time.sleep(1)

        new_dategen = sheet.Range("B2").Value

        if not accept_time_diff and original_dategen == new_dategen:
            config.logger.error("Tracker did not successfully refresh.")
            wb.Close()
            xlapp.Quit()
            continue

        wb.Save()
        wb.Close()
        xlapp.Quit()
        break




    del wb
    del xlapp

    wb = None
    xlapp = None

    config.logger.info("%d, %d" % (attempt, MAX_RETRIES))

    if int(attempt) < int(MAX_RETRIES):
        if type(new_dategen) != str:
            new_dategen = new_dategen.strftime("%Y/%m/%d %H:%M")
        return new_dategen
    else:
        return None


