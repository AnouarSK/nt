import ast
from odoo import api, fields, models
from odoo.tools.safe_eval import safe_eval
import logging
from . import s3_tool
import boto3
import botocore
from botocore.client import Config
from odoo.exceptions import UserError
_logger = logging.getLogger(__name__)

ASSETS = ["text/css", "application/javascript", "application/octet-stream"]


class S3Config(models.Model):

	_name = "s3.config"
	_description = "Model For Storing S3 Config Values"

	name = fields.Char(string='Name', help="Amazon S3 Cloud Config name", readonly=True)
	amazonS3bucket_name = fields.Char(
		string='Bucket Name', help="This allows users to store data in Bucket")
	amazonS3secretkey = fields.Char(
		string='Secret key', help="Amazon S3 Cloud Connection")
	amazonS3accessKeyId = fields.Char(
		string='Access Key Id', help="Amazon S3 Cloud Connection access key Id")
	bucket_location = fields.Char(
		string='Bucket Location', help="Amazon S3 Bucket Location")
	endpoint_url = fields.Char(
		string='Endpoint URL', help="By default Amazon S3 Endpoint URL", default="amazonaws.com")
	s3_location_constraint = fields.Char(
		string='Location Constraint', help="Amazon S3 Location Constraint", compute="_getLocationConstraint", readonly=True)

	is_store = fields.Boolean("Is Active", default=False)

	@api.onchange('amazonS3bucket_name', 'amazonS3secretkey', 'amazonS3accessKeyId', 'bucket_location','endpoint_url')
	def restrict_parameters(self):
		if self.is_store:
			raise UserError("Disable AWS S3 storage first!! \n\n NOTE: Make sure to restore Data from S3 before disabling AWS S3 storage.")
		else:
			pass

	def _getLocationConstraint(self):
		parameter = " "
		if self.is_store:
			parameter = "s3://%s:%s@%s&s3.%s.%s" % (self.amazonS3accessKeyId,
															   self.amazonS3secretkey, self.amazonS3bucket_name, self.bucket_location, self.endpoint_url)
		self.s3_location_constraint = parameter
		result = self.env['ir.config_parameter'].sudo().set_param(
			'ir_attachment.location', parameter)
		return result
	
	def check_bucket_availability(self, s3_client):
		_logger.info("check_bucket_availability")
		response = dict()
		response['status'] = False

		s3_buckets_list = s3_client.list_buckets()
		for buckets in s3_buckets_list.get('Buckets'):
			if buckets.get('Name') == self.amazonS3bucket_name:
				response['status'] = True
				response['message'] = "Bucket exists on the server."
				return response
		response['message'] = "Bucket doesn't exists, please check your configurations!!"
		return response
	
	def set_validated(self):
		"""
		Method to set the state as validated for S3 server.
		"""
		access_key_id =  self.amazonS3accessKeyId
		secret_key = self.amazonS3secretkey
		try:
			s3_client = boto3.client('s3', region_name =self.bucket_location,config=Config(signature_version='s3v4'),aws_access_key_id=access_key_id,aws_secret_access_key=secret_key)
			s3_client.list_buckets()
			conn_response = self.check_bucket_availability(s3_client)
			_logger.info(f"set_validated conn_response {conn_response}")
			return conn_response
                
		except (botocore.exceptions.ClientError, botocore.exceptions.EndpointConnectionError) as e:
			_logger.error("Error occurred: %s"%(str(e)))
			raise UserError("Error occurred: %s"%(str(e)))


	def toggle_store_active(self):
		if not self.is_store:
			"""
			Activate the AWS S3 Storage after testing connection.
			"""
			
			_logger.info(f"called toggle_store_active")
			connection_response = self.set_validated()

			_logger.info(f"called toggle_store_active response {connection_response}")
			if connection_response['status']:
				self.is_store = not self.is_store
			else:
				raise UserError(f"{connection_response['message']}")
		else:
			self.is_store = not self.is_store

	def toggle_store_inactive(self):
		_logger.info(f"called toggle_store_inactive")
		self.is_store = not self.is_store
