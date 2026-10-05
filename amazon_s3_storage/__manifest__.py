# -*- coding: utf-8 -*-
#################################################################################
# Author      : Webkul Software Pvt. Ltd. (<https://webkul.com/>)
# Copyright(c): 2015-Present Webkul Software Pvt. Ltd.
# All Rights Reserved.
#
#
#
# This program is copyright property of the author mentioned above.
# You can`t redistribute it and/or modify it.
#
#
# You should have received a copy of the License along with this program.
# If not, see <https://store.webkul.com/license.html/>
#################################################################################
{
  "name"                 :  "Amazon S3 Cloud Storage",
  "summary"              :  """Store your Odoo attachment to Amazon S3 cloud Storage""",
  "category"             :  "Document Management",
  "version"              :  "1.1.0",
  "author"               :  "Webkul Software Pvt. Ltd.",
  "license"              :  "Other proprietary",
  "website"              :  "https://store.webkul.com/Odoo-Amazon-S3-Cloud-Storage.html",
  "description"          :  """Store your Odoo attachment to Amazon S3 Cloud Storage. Keywords: amazon s3 storage | amazon s3 bucket storage | amazon cloud storage | Store odoo attachments on amazon s3 storage | sync odoo attachments on amazon s3 bucket | Odoo attachment storage | Odoo Amazon S3 integration | Odoo file storage solution | Odoo S3 cloud backup | Odoo cloud file storage | Odoo Amazon S3 configuration | Amazon S3 for Odoo |Odoo attachment management | Odoo cloud storage setup | Odoo S3 storage integration tutorial | S3 storage for Odoo attachments | Amazon S3 integration with Odoo | Odoo file management with S3 | Cloud-based storage for Odoo files | Store Odoo documents in Amazon S3 | Odoo document management cloud | Odoo S3 storage best practices | Amazon S3 Odoo module | S3 integration for Odoo | Odoo file backup to Amazon S3""",
  "depends"              :  [
                             'base_setup',
                             'web_tour',
                            ],
  "data"                 :  [
                             'security/ir.model.access.csv',
                             'data/default_data.xml',
                             'views/base_config_view.xml',
                            ],
  "images"               :  ['static/description/banner.png'],
  "application"          :  True,
  "installable"          :  True,
  "price"                :  149,
  "currency"             :  "USD",
  "pre_init_hook"        :  "pre_init_check",
  "external_dependencies":  {'python': ['boto3', 'botocore']},
}
