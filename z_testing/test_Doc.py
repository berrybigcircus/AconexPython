from unittest import TestCase

import pytest
from datetime import datetime, timezone
import xml.etree.ElementTree as ET

from Setup.APIcommon import et_findtagtext, datetime_input
from Setup.Doc import getDocumentLink, searchForDoc, create_doc_xml, searchForDocs, revert_docs
from Setup.FormField import createxmltemplate
from Setup.config import config
from z_testing.test_config import TestConfig
from unittest.mock import patch

class TestDoc(TestCase):
    @pytest.mark.integration
    def test_get_document_link(self):
        tconfig = TestConfig()
        tconfig.init_WPS()

        getDocumentLink(config, "1348828088504028609")

    def test_docfields(self):
        if not config.project():
            tconfig = TestConfig()
            tconfig.init_CMUH()
            config.docfields()

        assert config.docfields() is not None and not []
        assert config.return_doc_fields() is not None and not []
        assert config.mandatory_doc_fields() is not None and not []

        docfieldnames = [df.label() for df in config.docfields()]

        mandatorydocfieldnames = [df.label() for df in config.mandatory_doc_fields()]
        searchabledocfieldnames = [df.label() for df in config.return_doc_fields()]
        assert "Revision" in docfieldnames
        assert "Revision" in mandatorydocfieldnames
        assert "Revision" in searchabledocfieldnames
        assert "Created By" in mandatorydocfieldnames
        assert "Created By" in searchabledocfieldnames
        assert "Tracking ID" in searchabledocfieldnames
        assert "Tracking ID" not in [df.label() for df in config.required_return_doc_fields()]

        if config.projectname() == "Wolverhampton Police":
            assert "VDR Code" in mandatorydocfieldnames

        if config.projectname() == "MMUH UTC":
            assert "Select List 3" in mandatorydocfieldnames

    def test_searchfordoc(self):
        tconfig = TestConfig()
        tconfig.init_WPS()
        self.test_docfields()
        returnfields = ",".join([df.search_field() for df in config.required_return_doc_fields()]) + ",trackingid"

        docxml = searchForDoc(config, "docno:{}".format(config.project().getWFTrackerNumber()), returnfields)
        assert docxml is not None

        et_findtagtext(docxml, "Author")
        et_findtagtext(docxml, "DocumentStatus")
        et_findtagtext(docxml, "Vdrcode")
        return docxml


    def test_createdocxml(self):
        doctype = "Drawing"

        tconfig = TestConfig()
        tconfig.init_CMUH()

        docfields = config.get_creatable_doc_fields_for_type(doctype)
        xmldata = createxmltemplate("Document", docfields)

        et_findtagtext(xmldata, "SelectList3", is_optional=False)
        et_findtagtext(xmldata, "Vdrcode", is_optional=False)

        print(ET.tostring(xmldata.getroot(), encoding="unicode"))

    def test_mandatory_doc_fields(self):
        tconfig = TestConfig()
        tconfig.init_9910()
        dfields = config.mandatory_doc_fields()
        [print(df.identifier()) for df in dfields]

        assert config.searchForFormField("Select List 3") is not None

    def test_doc_statuses(self):
        tconfig = TestConfig()
        tconfig.init_9910()

        dstatuses = config.docStatuses()
        assert "S2 - Suitable for Information" in dstatuses.keys()

    def test_doctypes(self):
        tconfig = TestConfig()
        tconfig.init_CMUH()

        assert "Drawing" in config.docTypes().keys()

    def test_search_for_formfield(self):
        tconfig = TestConfig()

        tconfig.init_CDC()

        dfields = config.docfields()
        assert config.searchForFormField('Status')
        assert config.searchForFormField('To be revised?')


    def test_required_search_terms(self):
        tconfig = TestConfig()

        tconfig.init_ea()

        required_doc_fields = config.required_return_doc_fields()
        assert all(df.search_field() is not None for df in required_doc_fields), "Some required document fields have no search field"
        return_fields = ",".join([df.search_field() for df in required_doc_fields])
        assert "docno" in return_fields

        tconfig.init_CDC()
        required_doc_fields = config.required_return_doc_fields()
        assert all(df.search_field() is not None for df in
                   required_doc_fields), "Some required document fields have no search field"
        return_fields = ",".join([df.search_field() for df in required_doc_fields])
        assert "vdrcode" in return_fields

    def test_todays_docs(self):
        tconfig = TestConfig()
        tconfig.init_CDC()
        date_of_modifications = datetime.now()
        formatted_time = date_of_modifications.strftime(
            "%Y-%m-%dT%H:%M")  # this is used to check the modifications match the exact time inputted

        searchterm = "registered:{}".format(date_of_modifications.strftime("%Y%m%d"))
        return_fields = "docno,title,doctype,trackingid,revision,statusid,registered,versionnumber,discipline,author,vdrcode,category,milestonedate"
        docsxml = searchForDocs(config, searchterm, return_fields, show_doc_history="False")
        assert docsxml is not None

        print(formatted_time)

    def test_revert_docs(self):
        tconfig = TestConfig()
        tconfig.init_CMUH()
        date = datetime(2026, 11, 27, 11, 24, tzinfo=timezone.utc)
        with patch("builtins.input", return_value="N"):
            revert_docs(config, date)

