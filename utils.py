"""
IBM Cloud VPC Utilities
Provides VPC resource management functionality for IBM Cloud
"""

import logging
import re
from typing import Dict, List, Any, Optional
from datetime import datetime, timezone

import ibm_vpc
from ibm_cloud_sdk_core import ApiException
from ibm_cloud_sdk_core.authenticators import IAMAuthenticator
from ibm_cloud_networking_services import DnsSvcsV1, TransitGatewayApisV1
from ibm_platform_services import GlobalTaggingV1, IamIdentityV1, ResourceControllerV2, ResourceManagerV2

from pagination import fetch_all_pages, next_start_meta

logger = logging.getLogger(__name__)

_REGION_PATTERN = re.compile(r'[a-z]{2}-[a-z0-9]+')

# Page size when fetching every page of a DNS Services list (API maximum is 200)
DNS_PAGE_LIMIT = 200

# Global Catalog ID of the DNS Services offering (dns-svcs); filters Resource Controller instance lists
DNS_SERVICES_RESOURCE_ID = 'b4ed8a30-936f-11e9-b289-1d079699cbe5'

# Page size when fetching every page of a Global Tagging list (API maximum is 1000)
TAG_PAGE_LIMIT = 1000


class VPCManager:
    """Manages IBM Cloud VPC operations"""
    
    def __init__(self, authenticator: IAMAuthenticator):
        self.authenticator = authenticator
        self.vpc_clients = {}  # Cache VPC clients by region
        self.regions = []
        self._tgw_client: Optional[TransitGatewayApisV1] = None
        self._dns_client: Optional[DnsSvcsV1] = None
        self._tagging_client: Optional[GlobalTaggingV1] = None
        self._resource_manager_client: Optional[ResourceManagerV2] = None
        self._resource_controller_client: Optional[ResourceControllerV2] = None
        self._account_id: Optional[str] = None


    def _get_tgw_client(self) -> TransitGatewayApisV1:
        """Get or create the (global) Transit Gateway client."""
        if self._tgw_client is None:
            self._tgw_client = TransitGatewayApisV1(
                version='2024-06-20',
                authenticator=self.authenticator,
            )
        return self._tgw_client

    def _get_dns_client(self) -> DnsSvcsV1:
        """Get or create the (global) DNS Services client."""
        if self._dns_client is None:
            self._dns_client = DnsSvcsV1(authenticator=self.authenticator)
        return self._dns_client

    async def get_account_id(self) -> str:
        """Account ID that owns the configured API key, looked up once via IAM Identity and cached."""
        if self._account_id is None:
            try:
                response = IamIdentityV1(authenticator=self.authenticator).get_api_keys_details(
                    iam_api_key=self.authenticator.token_manager.apikey).get_result()
            except ApiException as e:
                logger.error(f"Error looking up the account ID of the API key: {e}")
                raise
            self._account_id = response['account_id']
        return self._account_id

    def _get_resource_controller_client(self) -> ResourceControllerV2:
        """Get or create the (global) Resource Controller client."""
        if self._resource_controller_client is None:
            self._resource_controller_client = ResourceControllerV2(authenticator=self.authenticator)
        return self._resource_controller_client

    def _get_resource_manager_client(self) -> ResourceManagerV2:
        """Get or create the (global) Resource Manager client."""
        if self._resource_manager_client is None:
            self._resource_manager_client = ResourceManagerV2(authenticator=self.authenticator)
        return self._resource_manager_client

    def _get_tagging_client(self) -> GlobalTaggingV1:
        """Get or create the (global) Global Tagging client."""
        if self._tagging_client is None:
            self._tagging_client = GlobalTaggingV1(authenticator=self.authenticator)
        return self._tagging_client

    def _get_vpc_client(self, region: str) -> ibm_vpc.VpcV1:
        """Get or create VPC client for a specific region"""
        if not isinstance(region, str) or not _REGION_PATTERN.fullmatch(region):
            raise ValueError(f"Invalid region: {region!r}")
        if region not in self.vpc_clients:
            service = ibm_vpc.VpcV1(
                version='2025-04-08',
                authenticator=self.authenticator
            )
            service.set_service_url(f'https://{region}.iaas.cloud.ibm.com/v1')
            self.vpc_clients[region] = service
        return self.vpc_clients[region]

    async def list_regions(self) -> Dict[str, Any]:
        """List all available regions"""
        # Use us-south to get region list
        service = self._get_vpc_client('us-south')
        response = service.list_regions().get_result()
        
        self.regions = [region['name'] for region in response['regions']]
        
        return {
            'regions': response['regions'],
            'count': len(response['regions'])
        }
    
    async def list_vpcs(self, region: Optional[str] = None) -> Dict[str, Any]:
        """List VPCs in specified region or all regions"""
        all_vpcs = []
        
        if region:
            regions_to_check = [region]
        else:
            # Get all regions if not cached
            if not self.regions:
                await self.list_regions()
            regions_to_check = self.regions
        
        for region_name in regions_to_check:
            try:
                vpcs, _ = await self._fetch_list(region_name, 'list_vpcs', 'vpcs')

                for vpc in vpcs:
                    vpc['region'] = region_name
                    all_vpcs.append(vpc)
                    
            except ApiException as e:
                logger.warning(f"Error listing VPCs in region {region_name}: {e}")
        
        return {
            'vpcs': all_vpcs,
            'count': len(all_vpcs),
            'regions_checked': regions_to_check
        }
    
    async def get_regional_vpc_counts(self) -> List[Dict[str, Any]]:
        """Return VPC counts and names per region for all known regions.

        Iterates over the API-reported regions and returns a list of dicts
        suitable for feeding into vpc_ui.build_regional_graph_html().
        """
        if not self.regions:
            await self.list_regions()

        results: List[Dict[str, Any]] = []
        for region_name in self.regions:
            try:
                vpcs, _ = await self._fetch_list(region_name, 'list_vpcs', 'vpcs')
                results.append({
                    'region_id': region_name,
                    'vpc_count': len(vpcs),
                    'vpc_names': [v.get('name', v.get('id', '')) for v in vpcs],
                })
            except ApiException as e:
                logger.warning(f"Could not fetch VPCs for region {region_name}: {e}")
                results.append({
                    'region_id': region_name,
                    'vpc_count': 0,
                    'vpc_names': [],
                })
        return results

    async def get_vpc(self, vpc_id: str, region: str) -> Dict[str, Any]:
        """Get details of a specific VPC"""
        service = self._get_vpc_client(region)
        vpc = service.get_vpc(id=vpc_id).get_result()
        vpc['region'] = region
        return vpc
    
    async def list_subnets(self, region: str, vpc_id: Optional[str] = None,
                           limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List subnets in a region, optionally filtered by VPC"""
        subnets, meta = await self._fetch_list(
            region, 'list_subnets', 'subnets', limit=limit, start=start, vpc_id=vpc_id)

        # Add additional subnet details
        for subnet in subnets:
            subnet['region'] = region
            subnet['available_ipv4_address_count'] = subnet.get('available_ipv4_address_count', 0)
            subnet['total_ipv4_address_count'] = subnet.get('total_ipv4_address_count', 0)
            
        return {
            'subnets': subnets,
            'count': len(subnets),
            'region': region,
            'vpc_filter': vpc_id,
            **meta
        }
    
    async def list_instances(self, region: str, vpc_id: Optional[str] = None,
                             limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List compute instances"""
        instances, meta = await self._fetch_list(
            region, 'list_instances', 'instances', limit=limit, start=start, vpc_id=vpc_id)

        # Summarize instance data
        instance_summary = []
        for instance in instances:
            instance_summary.append({
                'id': instance['id'],
                'name': instance['name'],
                'status': instance['status'],
                'profile': instance['profile']['name'],
                'vpc': instance['vpc'],
                'zone': instance['zone']['name'],
                'primary_network_interface': {
                    'id': instance['primary_network_interface']['id'],
                    'primary_ipv4_address': instance['primary_network_interface'].get('primary_ipv4_address')
                },
                'created_at': instance['created_at']
            })
        
        return {
            'instances': instance_summary,
            'count': len(instance_summary),
            'region': region,
            'vpc_filter': vpc_id,
            **meta
        }
    
    async def list_instance_profiles(self, region: str) -> Dict[str, Any]:
        """List available instance profiles"""
        service = self._get_vpc_client(region)
        response = service.list_instance_profiles().get_result()
        
        profiles = []
        for profile in response['profiles']:
            profiles.append({
                'name': profile['name'],
                'family': profile.get('family'),
                'vcpu_count': profile.get('vcpu_count'),
                'memory': profile.get('memory'),
                'network_interface_count': profile.get('network_interface_count'),
                'bandwidth': profile.get('bandwidth')
            })
        
        return {
            'profiles': profiles,
            'count': len(profiles),
            'region': region
        }
    
    async def list_public_gateways(self, region: str, vpc_id: Optional[str] = None,
                                   limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List public gateways (the VPC filter is applied client-side to the fetched page(s))"""
        gateways, meta = await self._fetch_list(
            region, 'list_public_gateways', 'public_gateways', limit=limit, start=start)

        # Filter by VPC if specified
        if vpc_id:
            gateways = [g for g in gateways if g['vpc']['id'] == vpc_id]

        return {
            'public_gateways': gateways,
            'count': len(gateways),
            'region': region,
            'vpc_filter': vpc_id,
            **meta
        }
    
    async def list_security_groups(self, region: str, vpc_id: Optional[str] = None,
                                   limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List security groups"""
        security_groups, meta = await self._fetch_list(
            region, 'list_security_groups', 'security_groups', limit=limit, start=start, vpc_id=vpc_id)

        # Summarize security groups
        sg_summary = []
        for sg in security_groups:
            sg_summary.append({
                'id': sg['id'],
                'name': sg['name'],
                'vpc': sg['vpc'],
                'rules_count': len(sg.get('rules', [])),
                'created_at': sg['created_at']
            })
        
        return {
            'security_groups': sg_summary,
            'count': len(sg_summary),
            'region': region,
            'vpc_filter': vpc_id,
            **meta
        }
    
    async def get_security_group(self, security_group_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific security group including rules"""
        service = self._get_vpc_client(region)
        response = service.get_security_group(id=security_group_id).get_result()
        response['region'] = region
        return response
    
    async def list_security_group_rules(self, security_group_id: str, region: str) -> Dict[str, Any]:
        """List all rules for a specific security group"""
        service = self._get_vpc_client(region)
        response = service.list_security_group_rules(security_group_id=security_group_id).get_result()
        
        return {
            'security_group_id': security_group_id,
            'rules': response['rules'],
            'count': len(response['rules']),
            'region': region
        }
    
    async def analyze_ssh_security_groups(self, region: str, vpc_id: Optional[str] = None) -> Dict[str, Any]:
        """Find security groups with SSH access open to 0.0.0.0/0"""
        service = self._get_vpc_client(region)

        # Get all security groups (all pages), filtered by VPC if specified
        security_groups, _ = await self._fetch_list(
            region, 'list_security_groups', 'security_groups', vpc_id=vpc_id)
        
        risky_groups = []
        
        for sg in security_groups:
            try:
                # Get rules for this security group
                rules_response = service.list_security_group_rules(security_group_id=sg['id']).get_result()
                rules = rules_response['rules']
                
                risky_rules = []
                for rule in rules:
                    # Check for SSH access from anywhere
                    if (rule.get('protocol') == 'tcp' and 
                        rule.get('direction') == 'inbound'):
                        
                        # Check if port 22 is included in the rule
                        port_min = rule.get('port_min', 0)
                        port_max = rule.get('port_max', 65535)
                        
                        if port_min <= 22 <= port_max:
                            # Check if source is 0.0.0.0/0
                            remote = rule.get('remote', {})
                            if (isinstance(remote, dict) and 
                                remote.get('cidr_block') == '0.0.0.0/0'):
                                risky_rules.append(rule)
                
                if risky_rules:
                    risky_groups.append({
                        'security_group_id': sg['id'],
                        'security_group_name': sg['name'],
                        'vpc': sg['vpc'],
                        'risky_rules': risky_rules,
                        'rule_count': len(risky_rules)
                    })
                    
            except ApiException as e:
                logger.warning(f"Error analyzing security group {sg['id']}: {e}")
        
        return {
            'risky_security_groups': risky_groups,
            'count': len(risky_groups),
            'region': region,
            'vpc_filter': vpc_id,
            'analysis_type': 'SSH access from 0.0.0.0/0'
        }
    
    async def analyze_security_groups_by_protocol(self, region: str, protocol: str, 
                                                 port: Optional[int] = None, 
                                                 source_cidr: str = '0.0.0.0/0',
                                                 vpc_id: Optional[str] = None) -> Dict[str, Any]:
        """Analyze security groups for specific protocol/port combinations from a source CIDR"""
        service = self._get_vpc_client(region)

        # Get all security groups (all pages), filtered by VPC if specified
        security_groups, _ = await self._fetch_list(
            region, 'list_security_groups', 'security_groups', vpc_id=vpc_id)
        
        matching_groups = []
        
        for sg in security_groups:
            try:
                # Get rules for this security group
                rules_response = service.list_security_group_rules(security_group_id=sg['id']).get_result()
                rules = rules_response['rules']
                
                matching_rules = []
                for rule in rules:
                    # Check protocol and direction
                    if (rule.get('protocol') == protocol and 
                        rule.get('direction') == 'inbound'):
                        
                        # Check port if specified
                        if port is not None:
                            port_min = rule.get('port_min', 0)
                            port_max = rule.get('port_max', 65535)
                            
                            if not (port_min <= port <= port_max):
                                continue
                        
                        # Check source CIDR
                        remote = rule.get('remote', {})
                        if (isinstance(remote, dict) and 
                            remote.get('cidr_block') == source_cidr):
                            matching_rules.append(rule)
                
                if matching_rules:
                    matching_groups.append({
                        'security_group_id': sg['id'],
                        'security_group_name': sg['name'],
                        'vpc': sg['vpc'],
                        'matching_rules': matching_rules,
                        'rule_count': len(matching_rules)
                    })
                    
            except ApiException as e:
                logger.warning(f"Error analyzing security group {sg['id']}: {e}")
        
        analysis_desc = f"{protocol.upper()}"
        if port:
            analysis_desc += f" port {port}"
        analysis_desc += f" from {source_cidr}"
        
        return {
            'matching_security_groups': matching_groups,
            'count': len(matching_groups),
            'region': region,
            'vpc_filter': vpc_id,
            'analysis_type': analysis_desc,
            'criteria': {
                'protocol': protocol,
                'port': port,
                'source_cidr': source_cidr
            }
        }
    
    async def list_floating_ips(self, region: str, limit: Optional[int] = None,
                                start: Optional[str] = None) -> Dict[str, Any]:
        """List floating IPs in a region"""
        floating_ips, meta = await self._fetch_list(
            region, 'list_floating_ips', 'floating_ips', limit=limit, start=start)

        return {
            'floating_ips': floating_ips,
            'count': len(floating_ips),
            'region': region,
            **meta
        }
    
    async def list_routing_tables(self, region: str, vpc_id: str,
                                 start: Optional[str] = None,
                                 limit: Optional[int] = None,
                                 is_default: Optional[bool] = None,
                                 name: Optional[str] = None) -> Dict[str, Any]:
        """List routing tables in a VPC (vpc_id is required)"""
        service = self._get_vpc_client(region)
        
        try:
            # Build parameters dict, excluding None values
            params = {
                'vpc_id': vpc_id,
                'start': start,
                'limit': limit,
                'is_default': is_default
            }
            
            # Remove None values
            params = {k: v for k, v in params.items() if v is not None}
            
            logger.debug(f"Calling list_vpc_routing_tables with params: {params}")
            response = service.list_vpc_routing_tables(**params).get_result()
            logger.debug(f"Got response keys: {list(response.keys())}")
            
            # Extract and enhance routing table information
            routing_tables = []
            response_tables = response.get('routing_tables', [])
            logger.debug(f"Found {len(response_tables)} routing tables")
            
            for table in response_tables:
                table_info = {
                    'id': table.get('id', 'unknown'),
                    'name': table.get('name', 'unknown'),
                    'vpc': table.get('vpc', {}),
                    'is_default': table.get('is_default', False),
                    'lifecycle_state': table.get('lifecycle_state', 'unknown'),
                    'resource_group': table.get('resource_group', {}),
                    'created_at': table.get('created_at', 'unknown'),
                    'href': table.get('href', 'unknown'),
                    'route_direct_link_ingress': table.get('route_direct_link_ingress', False),
                    'route_transit_gateway_ingress': table.get('route_transit_gateway_ingress', False),
                    'route_vpc_zone_ingress': table.get('route_vpc_zone_ingress', False)
                }
                
                # Add subnets if present
                if 'subnets' in table and table['subnets']:
                    subnets = []
                    for subnet in table['subnets']:
                        subnets.append({
                            'id': subnet.get('id', 'unknown'),
                            'name': subnet.get('name', 'unknown'),
                            'href': subnet.get('href', 'unknown')
                        })
                    table_info['subnets'] = subnets
                
                # Add routes count if present
                if 'routes' in table:
                    table_info['routes_count'] = len(table['routes'])
                
                routing_tables.append(table_info)
            
            # Apply name filter if specified (since API doesn't support it)
            if name:
                routing_tables = [rt for rt in routing_tables if name.lower() in rt['name'].lower()]
            
            return {
                **next_start_meta(response),
                'routing_tables': routing_tables,
                'count': len(routing_tables),
                'region': region,
                'filters': {
                    'vpc_id': vpc_id,
                    'is_default': is_default,
                    'name': name
                }
            }
            
        except Exception as e:
            logger.error(f"Error listing routing tables in region {region}: {str(e)}")
            logger.debug(f"Exception details: {type(e).__name__}: {e}")
            return {
                'error': str(e),
                'region': region,
                'routing_tables': [],
                'count': 0
            }
    
    async def get_routing_table(self, vpc_id: str, routing_table_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific routing table"""
        service = self._get_vpc_client(region)
        
        try:
            logger.debug(f"Getting VPC routing table {routing_table_id} in VPC {vpc_id} in region {region}")
            response = service.get_vpc_routing_table(vpc_id=vpc_id, id=routing_table_id).get_result()
            
            # Extract and enhance routing table information
            table_info = {
                'id': response.get('id', 'unknown'),
                'name': response.get('name', 'unknown'),
                'vpc': response.get('vpc', {}),
                'is_default': response.get('is_default', False),
                'lifecycle_state': response.get('lifecycle_state', 'unknown'),
                'resource_group': response.get('resource_group', {}),
                'created_at': response.get('created_at', 'unknown'),
                'href': response.get('href', 'unknown'),
                'route_direct_link_ingress': response.get('route_direct_link_ingress', False),
                'route_transit_gateway_ingress': response.get('route_transit_gateway_ingress', False),
                'route_vpc_zone_ingress': response.get('route_vpc_zone_ingress', False)
            }
            
            # Add subnets if present
            if 'subnets' in response and response['subnets']:
                subnets = []
                for subnet in response['subnets']:
                    subnets.append({
                        'id': subnet.get('id', 'unknown'),
                        'name': subnet.get('name', 'unknown'),
                        'href': subnet.get('href', 'unknown')
                    })
                table_info['subnets'] = subnets
            
            # Add routes if present
            if 'routes' in response and response['routes']:
                routes = []
                for route in response['routes']:
                    route_info = {
                        'id': route.get('id', 'unknown'),
                        'name': route.get('name', 'unknown'),
                        'destination': route.get('destination', 'unknown'),
                        'action': route.get('action', 'unknown'),
                        'zone': route.get('zone', {}),
                        'created_at': route.get('created_at', 'unknown'),
                        'href': route.get('href', 'unknown'),
                        'lifecycle_state': route.get('lifecycle_state', 'unknown')
                    }
                    
                    # Add next hop information
                    if 'next_hop' in route:
                        route_info['next_hop'] = route['next_hop']
                    
                    routes.append(route_info)
                
                table_info['routes'] = routes
                table_info['routes_count'] = len(routes)
            
            return table_info
            
        except Exception as e:
            logger.error(f"Error getting routing table {routing_table_id} in region {region}: {str(e)}")
            logger.debug(f"Exception details: {type(e).__name__}: {e}")
            return {
                'error': str(e),
                'vpc_id': vpc_id,
                'routing_table_id': routing_table_id,
                'region': region
            }
    
    async def list_routing_table_routes(self, vpc_id: str, routing_table_id: str, region: str,
                                        limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List the routes of a routing table"""
        return await self._list_resources(region, 'list_vpc_routing_table_routes', 'routes', vpc_id,
                                          routing_table_id, limit=limit, start=start)

    async def get_routing_table_route(self, vpc_id: str, routing_table_id: str, route_id: str,
                                      region: str) -> Dict[str, Any]:
        """Get one route of a routing table"""
        return await self._get_resource(region, 'get_vpc_routing_table_route', vpc_id, routing_table_id, route_id)

    async def find_routing_table_by_name(self, region: str, vpc_id: str, name: str) -> Dict[str, Any]:
        """Find a routing table by name and return its UUID and details"""
        try:
            # Use the existing list_routing_tables method to search by name
            tables_result = await self.list_routing_tables(region, vpc_id, name=name)
            
            if 'error' in tables_result:
                return {
                    'error': tables_result['error'],
                    'region': region,
                    'vpc_id': vpc_id,
                    'name': name
                }
            
            matching_tables = tables_result.get('routing_tables', [])
            
            if not matching_tables:
                return {
                    'error': f"No routing table found with name '{name}' in VPC {vpc_id}",
                    'region': region,
                    'vpc_id': vpc_id,
                    'name': name,
                    'found_count': 0
                }
            
            # Check for exact match first
            exact_matches = [table for table in matching_tables if table['name'] == name]
            
            if exact_matches:
                if len(exact_matches) > 1:
                    # Multiple exact matches - return all with warning
                    return {
                        'warning': f"Multiple routing tables found with exact name '{name}'",
                        'region': region,
                        'vpc_id': vpc_id,
                        'name': name,
                        'found_count': len(exact_matches),
                        'matches': exact_matches,
                        'primary_match': exact_matches[0]  # Return first as primary
                    }
                else:
                    # Single exact match - ideal case
                    return {
                        'region': region,
                        'vpc_id': vpc_id,
                        'name': name,
                        'found_count': 1,
                        'match': exact_matches[0],
                        'id': exact_matches[0]['id']  # Convenience field for easy access
                    }
            else:
                # No exact matches, return partial matches with warning
                return {
                    'warning': f"No exact match found for '{name}', returning partial matches",
                    'region': region,
                    'vpc_id': vpc_id,
                    'name': name,
                    'found_count': len(matching_tables),
                    'matches': matching_tables
                }
                
        except Exception as e:
            logger.error(f"Error finding routing table by name '{name}' in region {region}: {str(e)}")
            return {
                'error': str(e),
                'region': region,
                'vpc_id': vpc_id,
                'name': name
            }
    
    # Backup Policy Methods
    async def list_backup_policies(self, region: str, 
                                 resource_group_id: Optional[str] = None,
                                 name: Optional[str] = None,
                                 tag: Optional[str] = None,
                                 start: Optional[str] = None,
                                 limit: Optional[int] = None) -> Dict[str, Any]:
        """List backup policies in a region"""
        service = self._get_vpc_client(region)
        
        try:
            response = service.list_backup_policies(
                start=start,
                limit=limit,
                resource_group_id=resource_group_id,
                name=name,
                tag=tag
            ).get_result()
            
            policies = response.get('backup_policies', [])
            
            # Add region info to each policy
            for policy in policies:
                policy['region'] = region
            
            return {
                **next_start_meta(response),
                'backup_policies': policies,
                'count': len(policies),
                'region': region,
                'filters': {
                    'resource_group_id': resource_group_id,
                    'name': name,
                    'tag': tag
                }
            }
        except ApiException as e:
            logger.error(f"Error listing backup policies in region {region}: {e}")
            raise
    
    async def list_backup_policy_jobs(self, backup_policy_id: str, region: str,
                                    status: Optional[str] = None,
                                    backup_policy_plan_id: Optional[str] = None,
                                    start: Optional[str] = None,
                                    limit: Optional[int] = None,
                                    sort: Optional[str] = None,
                                    source_id: Optional[str] = None,
                                    target_snapshots_id: Optional[str] = None,
                                    target_snapshots_crn: Optional[str] = None) -> Dict[str, Any]:
        """List jobs for a specific backup policy"""
        service = self._get_vpc_client(region)
        
        try:
            response = service.list_backup_policy_jobs(
                backup_policy_id=backup_policy_id,
                status=status,
                backup_policy_plan_id=backup_policy_plan_id,
                start=start,
                limit=limit,
                sort=sort,
                source_id=source_id,
                target_snapshots_id=target_snapshots_id,
                target_snapshots_crn=target_snapshots_crn
            ).get_result()
            
            jobs = response.get('jobs', [])
            
            # Add metadata to each job
            for job in jobs:
                job['region'] = region
                job['backup_policy_id'] = backup_policy_id
            
            # Summarize job statuses
            status_summary = {}
            for job in jobs:
                job_status = job.get('status', 'unknown')
                status_summary[job_status] = status_summary.get(job_status, 0) + 1
            
            return {
                **next_start_meta(response),
                'jobs': jobs,
                'count': len(jobs),
                'backup_policy_id': backup_policy_id,
                'region': region,
                'status_summary': status_summary,
                'filters': {
                    'status': status,
                    'backup_policy_plan_id': backup_policy_plan_id,
                    'source_id': source_id
                }
            }
        except ApiException as e:
            logger.error(f"Error listing backup policy jobs for policy {backup_policy_id}: {e}")
            raise
    
    async def list_backup_policy_plans(self, backup_policy_id: str, region: str,
                                     name: Optional[str] = None) -> Dict[str, Any]:
        """List plans for a specific backup policy"""
        service = self._get_vpc_client(region)
        
        try:
            response = service.list_backup_policy_plans(
                backup_policy_id=backup_policy_id,
                name=name
            ).get_result()
            
            plans = response.get('plans', [])
            
            # Add metadata to each plan
            for plan in plans:
                plan['region'] = region
                plan['backup_policy_id'] = backup_policy_id
            
            return {
                'plans': plans,
                'count': len(plans),
                'backup_policy_id': backup_policy_id,
                'region': region,
                'filters': {
                    'name': name
                }
            }
        except ApiException as e:
            logger.error(f"Error listing backup policy plans for policy {backup_policy_id}: {e}")
            raise
    
    async def get_backup_policy_summary(self, backup_policy_id: str, region: str) -> Dict[str, Any]:
        """Get comprehensive information about a backup policy including plans and recent jobs"""
        summary = {
            'backup_policy_id': backup_policy_id,
            'region': region,
            'timestamp': datetime.now().isoformat()
        }
        
        try:
            # Get policy details (this would require get_backup_policy method)
            service = self._get_vpc_client(region)
            policy_response = service.get_backup_policy(id=backup_policy_id).get_result()
            summary['policy_details'] = policy_response
            summary['policy_details']['region'] = region
        except Exception as e:
            summary['policy_details'] = {'error': str(e)}
        
        try:
            # Get plans
            plans_data = await self.list_backup_policy_plans(backup_policy_id, region)
            summary['plans'] = {
                'count': plans_data['count'],
                'plans': plans_data['plans']
            }
        except Exception as e:
            summary['plans'] = {'error': str(e)}
        
        try:
            # Get recent jobs (last 50)
            jobs_data = await self.list_backup_policy_jobs(
                backup_policy_id, region, limit=50, sort='-created_at'
            )
            summary['recent_jobs'] = {
                'count': jobs_data['count'],
                'status_summary': jobs_data['status_summary'],
                'jobs': jobs_data['jobs'][:10]  # Only include last 10 jobs in summary
            }
        except Exception as e:
            summary['recent_jobs'] = {'error': str(e)}
        
        return summary
    
    async def analyze_backup_policies(self, region: str, 
                                    resource_group_id: Optional[str] = None) -> Dict[str, Any]:
        """Analyze backup policies in a region for health and compliance"""
        try:
            # Get all backup policies
            policies = []
            start = None
            while True:
                policies_data = await self.list_backup_policies(
                    region, resource_group_id=resource_group_id, start=start, limit=100
                )
                policies.extend(policies_data['backup_policies'])
                start = policies_data.get('next_start')
                if not start:
                    break
            
            analysis = {
                'region': region,
                'timestamp': datetime.now().isoformat(),
                'total_policies': len(policies),
                'policy_health': [],
                'summary': {
                    'active_policies': 0,
                    'inactive_policies': 0,
                    'policies_with_failed_jobs': 0,
                    'policies_without_recent_jobs': 0
                }
            }
            
            for policy in policies:
                policy_id = policy['id']
                policy_name = policy.get('name', 'Unnamed')
                
                policy_health = {
                    'policy_id': policy_id,
                    'policy_name': policy_name,
                    'status': policy.get('lifecycle_state', 'unknown'),
                    'issues': []
                }
                
                # Check if policy is active
                if policy.get('lifecycle_state') == 'stable':
                    analysis['summary']['active_policies'] += 1
                else:
                    analysis['summary']['inactive_policies'] += 1
                    policy_health['issues'].append('Policy is not in stable state')
                
                try:
                    # Check recent jobs
                    jobs_data = await self.list_backup_policy_jobs(
                        policy_id, region, limit=10, sort='-created_at'
                    )
                    
                    recent_jobs = jobs_data['jobs']
                    if not recent_jobs:
                        analysis['summary']['policies_without_recent_jobs'] += 1
                        policy_health['issues'].append('No recent backup jobs found')
                    else:
                        # Check for failed jobs
                        failed_jobs = [j for j in recent_jobs if j.get('status') == 'failed']
                        if failed_jobs:
                            analysis['summary']['policies_with_failed_jobs'] += 1
                            policy_health['issues'].append(f'{len(failed_jobs)} recent failed jobs')
                        
                        policy_health['last_job_status'] = recent_jobs[0].get('status')
                        policy_health['last_job_date'] = recent_jobs[0].get('created_at')
                
                except Exception as e:
                    policy_health['issues'].append(f'Error retrieving jobs: {str(e)}')
                
                analysis['policy_health'].append(policy_health)
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error analyzing backup policies in region {region}: {e}")
            raise
    
    async def get_vpc_resources_summary(self, vpc_id: str, region: str) -> Dict[str, Any]:
        """Get a comprehensive summary of all resources in a VPC"""
        summary = {
            'vpc_id': vpc_id,
            'region': region,
            'timestamp': datetime.now().isoformat(),
            'resources': {}
        }
        
        # Get VPC details
        try:
            vpc = await self.get_vpc(vpc_id, region)
            summary['vpc_details'] = {
                'name': vpc['name'],
                'status': vpc['status'],
                'created_at': vpc['created_at']
            }
        except Exception as e:
            summary['vpc_details'] = {'error': str(e)}
        
        # Count subnets
        try:
            subnets_data = await self.list_subnets(region, vpc_id)
            summary['resources']['subnets'] = {
                'count': subnets_data['count'],
                'zones': list(set(s['zone']['name'] for s in subnets_data['subnets']))
            }
        except Exception as e:
            summary['resources']['subnets'] = {'error': str(e)}
        
        # Count instances
        try:
            instances_data = await self.list_instances(region, vpc_id)
            summary['resources']['instances'] = {
                'count': instances_data['count'],
                'by_status': {}
            }
            for instance in instances_data['instances']:
                status = instance['status']
                summary['resources']['instances']['by_status'][status] = \
                    summary['resources']['instances']['by_status'].get(status, 0) + 1
        except Exception as e:
            summary['resources']['instances'] = {'error': str(e)}
        
        # Count security groups
        try:
            sg_data = await self.list_security_groups(region, vpc_id)
            summary['resources']['security_groups'] = {
                'count': sg_data['count']
            }
        except Exception as e:
            summary['resources']['security_groups'] = {'error': str(e)}
        
        # Count public gateways
        try:
            pg_data = await self.list_public_gateways(region, vpc_id)
            summary['resources']['public_gateways'] = {
                'count': pg_data['count']
            }
        except Exception as e:
            summary['resources']['public_gateways'] = {'error': str(e)}
        
        # Analyze SSH security
        try:
            ssh_analysis = await self.analyze_ssh_security_groups(region, vpc_id)
            summary['security_analysis'] = {
                'ssh_open_to_internet': {
                    'risky_groups_count': ssh_analysis['count'],
                    'risky_groups': [
                        {
                            'name': group['security_group_name'],
                            'id': group['security_group_id']
                        } for group in ssh_analysis['risky_security_groups']
                    ]
                }
            }
        except Exception as e:
            summary['security_analysis'] = {'error': str(e)}
        
        return summary

    async def list_vpn_gateways(self, region: str, vpc_id: Optional[str] = None, limit: int = 50, start: Optional[str] = None) -> Dict[str, Any]:
        """List VPN gateways in a region with optional VPC filtering"""
        try:
            service = self._get_vpc_client(region)
            
            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            
            response = service.list_vpn_gateways(**kwargs).get_result()
            gateways = response.get('vpn_gateways', [])
            
            # Filter by VPC if specified
            if vpc_id:
                gateways = [gw for gw in gateways if gw.get('vpc', {}).get('id') == vpc_id]
            
            # Add region context
            for gateway in gateways:
                gateway['region'] = region
            
            return {
                **next_start_meta(response),
                'vpn_gateways': gateways,
                'count': len(gateways),
                'region': region,
                'vpc_id': vpc_id
            }
            
        except ApiException as e:
            logger.error(f"Error listing VPN gateways in region {region}: {e}")
            raise

    async def get_vpn_gateway(self, vpn_gateway_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific VPN gateway"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_vpn_gateway(vpn_gateway_id).get_result()
            
            # Add region context
            response['region'] = region
            
            return response
            
        except ApiException as e:
            logger.error(f"Error getting VPN gateway {vpn_gateway_id} in region {region}: {e}")
            raise

    async def list_vpn_servers(self, region: str, limit: int = 50, start: Optional[str] = None, name: Optional[str] = None) -> Dict[str, Any]:
        """List VPN servers in a region with optional name filtering"""
        try:
            service = self._get_vpc_client(region)
            
            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            if name:
                kwargs["name"] = name
            
            response = service.list_vpn_servers(**kwargs).get_result()
            servers = response.get('vpn_servers', [])
            
            # Add region context
            for server in servers:
                server['region'] = region
            
            return {
                **next_start_meta(response),
                'vpn_servers': servers,
                'count': len(servers),
                'region': region
            }
            
        except ApiException as e:
            logger.error(f"Error listing VPN servers in region {region}: {e}")
            raise

    async def get_vpn_server(self, vpn_server_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific VPN server including authentication methods"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_vpn_server(vpn_server_id).get_result()
            
            # Add region context
            response['region'] = region
            
            # Extract and highlight authentication information if available
            auth_info = {}
            
            # Check for certificate-based authentication
            if 'certificate_instance' in response:
                auth_info['certificate_based'] = {
                    'enabled': True,
                    'certificate_instance': response.get('certificate_instance')
                }
            
            # Check for client authentication methods
            if 'client_authentication' in response:
                auth_info['client_authentication'] = response['client_authentication']
            
            # Check for authentication method in the response
            if 'authentication' in response:
                auth_info['authentication_method'] = response['authentication']
            
            # Add authentication summary if we found any auth info
            if auth_info:
                response['authentication_summary'] = auth_info
            
            return response
            
        except ApiException as e:
            logger.error(f"Error getting VPN server {vpn_server_id} in region {region}: {e}")
            raise

    async def list_ike_policies(self, region: str, limit: Optional[int] = None,
                                start: Optional[str] = None) -> Dict[str, Any]:
        """List IKE policies in a region"""
        return await self._list_resources(region, 'list_ike_policies', 'ike_policies', limit=limit, start=start)

    async def list_ipsec_policies(self, region: str, limit: Optional[int] = None,
                                  start: Optional[str] = None) -> Dict[str, Any]:
        """List IPsec policies in a region"""
        return await self._list_resources(region, 'list_ipsec_policies', 'ipsec_policies', limit=limit, start=start)

    async def list_vpn_gateway_connections(self, vpn_gateway_id: str, region: str, status: Optional[str] = None,
                                           limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List the connections of a VPN gateway, optionally only those with a given status (up or down)"""
        return await self._list_resources(region, 'list_vpn_gateway_connections', 'connections', vpn_gateway_id,
                                          limit=limit, start=start, status=status)

    async def get_vpn_gateway_connection(self, vpn_gateway_id: str, connection_id: str,
                                         region: str) -> Dict[str, Any]:
        """Get one connection of a VPN gateway"""
        return await self._get_resource(region, 'get_vpn_gateway_connection', vpn_gateway_id, connection_id)

    async def list_vpn_gateway_connection_local_cidrs(self, vpn_gateway_id: str, connection_id: str,
                                                      region: str) -> Dict[str, Any]:
        """List the local CIDRs of a connection (policy-mode VPN gateways only)"""
        return await self._get_resource(
            region, 'list_vpn_gateway_connections_local_cidrs', vpn_gateway_id, connection_id)

    async def list_vpn_gateway_connection_peer_cidrs(self, vpn_gateway_id: str, connection_id: str,
                                                     region: str) -> Dict[str, Any]:
        """List the peer CIDRs of a connection (policy-mode VPN gateways only)"""
        return await self._get_resource(
            region, 'list_vpn_gateway_connections_peer_cidrs', vpn_gateway_id, connection_id)

    async def list_ike_policy_connections(self, ike_policy_id: str, region: str, limit: Optional[int] = None,
                                          start: Optional[str] = None) -> Dict[str, Any]:
        """List the VPN gateway connections that use an IKE policy"""
        return await self._list_resources(region, 'list_ike_policy_connections', 'connections', ike_policy_id,
                                          limit=limit, start=start)

    async def list_ipsec_policy_connections(self, ipsec_policy_id: str, region: str, limit: Optional[int] = None,
                                            start: Optional[str] = None) -> Dict[str, Any]:
        """List the VPN gateway connections that use an IPsec policy"""
        return await self._list_resources(region, 'list_ipsec_policy_connections', 'connections', ipsec_policy_id,
                                          limit=limit, start=start)

    async def get_ike_policy(self, ike_policy_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific IKE policy"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_ike_policy(ike_policy_id).get_result()
            
            # Add region context
            response['region'] = region
            
            return response
            
        except ApiException as e:
            logger.error(f"Error getting IKE policy {ike_policy_id} in region {region}: {e}")
            raise

    async def get_ipsec_policy(self, ipsec_policy_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific IPsec policy"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_ipsec_policy(ipsec_policy_id).get_result()
            
            # Add region context
            response['region'] = region
            
            return response
            
        except ApiException as e:
            logger.error(f"Error getting IPsec policy {ipsec_policy_id} in region {region}: {e}")
            raise

    async def get_vpn_server_client_configuration(self, vpn_server_id: str, region: str) -> Dict[str, Any]:
        """Get client configuration for a VPN server"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_vpn_server_client_configuration(vpn_server_id).get_result()
            
            # The API returns a string containing the client configuration file content
            # Handle potential encoding issues with the configuration string
            if isinstance(response, bytes):
                try:
                    config_content = response.decode('utf-8')
                except UnicodeDecodeError:
                    # If it's binary data that can't be decoded, base64 encode it
                    import base64
                    config_content = base64.b64encode(response).decode('ascii')
                    encoding_used = "base64"
                else:
                    encoding_used = "utf-8"
            else:
                # Already a string - ensure it's properly encoded
                try:
                    config_content = str(response).encode('utf-8').decode('utf-8')
                    encoding_used = "utf-8"
                except UnicodeDecodeError:
                    # If there are encoding issues, replace problematic characters
                    config_content = str(response).encode('utf-8', errors='replace').decode('utf-8')
                    encoding_used = "utf-8-replaced"
            
            # Return structured response with metadata
            result = {
                'vpn_server_id': vpn_server_id,
                'region': region,
                'client_configuration_content': config_content,
                'metadata': {
                    'content_type': 'openvpn_configuration',
                    'encoding': encoding_used,
                    'description': 'OpenVPN client configuration file content'
                }
            }
            
            return result
            
        except ApiException as e:
            logger.error(f"Error getting VPN server client configuration for {vpn_server_id} in region {region}: {e}")
            raise

    async def list_vpn_server_clients(self, vpn_server_id: str, region: str, limit: int = 50, start: Optional[str] = None, sort: Optional[str] = None) -> Dict[str, Any]:
        """List clients for a VPN server"""
        try:
            service = self._get_vpc_client(region)
            
            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            if sort:
                kwargs["sort"] = sort
            
            response = service.list_vpn_server_clients(vpn_server_id, **kwargs).get_result()
            clients = response.get('clients', [])
            
            # Add region context and additional metadata
            for client in clients:
                client['region'] = region
                client['vpn_server_id'] = vpn_server_id
            
            return {
                **next_start_meta(response),
                'vpn_server_id': vpn_server_id,
                'clients': clients,
                'count': len(clients),
                'region': region,
                'total_count': response.get('total_count', len(clients)),
                'limit': response.get('limit', limit)
            }
            
        except ApiException as e:
            logger.error(f"Error listing VPN server clients for {vpn_server_id} in region {region}: {e}")
            raise

    async def list_virtual_network_interfaces(self, region: str, resource_group_id: Optional[str] = None, limit: int = 50, start: Optional[str] = None) -> Dict[str, Any]:
        """List virtual network interfaces in a region"""
        try:
            service = self._get_vpc_client(region)

            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            if resource_group_id:
                kwargs["resource_group_id"] = resource_group_id

            response = service.list_virtual_network_interfaces(**kwargs).get_result()
            vnis = response.get('virtual_network_interfaces', [])

            for vni in vnis:
                vni['region'] = region

            return {
                **next_start_meta(response),
                'virtual_network_interfaces': vnis,
                'count': len(vnis),
                'region': region,
                'total_count': response.get('total_count', len(vnis)),
                'limit': response.get('limit', limit)
            }

        except ApiException as e:
            logger.error(f"Error listing virtual network interfaces in region {region}: {e}")
            raise

    async def get_virtual_network_interface(self, vni_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific virtual network interface"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_virtual_network_interface(vni_id).get_result()

            response['region'] = region

            return response

        except ApiException as e:
            logger.error(f"Error getting virtual network interface {vni_id} in region {region}: {e}")
            raise

    async def list_virtual_network_interface_ips(self, vni_id: str, region: str, limit: int = 50, start: Optional[str] = None, sort: Optional[str] = None) -> Dict[str, Any]:
        """List reserved IPs bound to a virtual network interface"""
        try:
            service = self._get_vpc_client(region)

            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            if sort:
                kwargs["sort"] = sort

            response = service.list_virtual_network_interface_ips(vni_id, **kwargs).get_result()
            ips = response.get('ips', [])

            for ip in ips:
                ip['region'] = region

            return {
                **next_start_meta(response),
                'virtual_network_interface_id': vni_id,
                'ips': ips,
                'count': len(ips),
                'region': region,
                'total_count': response.get('total_count', len(ips))
            }

        except ApiException as e:
            logger.error(f"Error listing IPs for virtual network interface {vni_id} in region {region}: {e}")
            raise

    async def list_flow_log_collectors(self, region: str, vpc_id: Optional[str] = None,
                                        resource_group_id: Optional[str] = None,
                                        name: Optional[str] = None,
                                        target_id: Optional[str] = None,
                                        target_resource_type: Optional[str] = None,
                                        limit: int = 50, start: Optional[str] = None) -> Dict[str, Any]:
        """List flow log collectors in a region"""
        try:
            service = self._get_vpc_client(region)

            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            if vpc_id:
                kwargs["vpc_id"] = vpc_id
            if resource_group_id:
                kwargs["resource_group_id"] = resource_group_id
            if name:
                kwargs["name"] = name
            if target_id:
                kwargs["target_id"] = target_id
            if target_resource_type:
                kwargs["target_resource_type"] = target_resource_type

            response = service.list_flow_log_collectors(**kwargs).get_result()
            collectors = response.get('flow_log_collectors', [])

            for collector in collectors:
                collector['region'] = region

            return {
                **next_start_meta(response),
                'flow_log_collectors': collectors,
                'count': len(collectors),
                'region': region,
                'total_count': response.get('total_count', len(collectors)),
                'limit': response.get('limit', limit)
            }

        except ApiException as e:
            logger.error(f"Error listing flow log collectors in region {region}: {e}")
            raise

    async def get_flow_log_collector(self, flow_log_collector_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific flow log collector"""
        try:
            service = self._get_vpc_client(region)
            response = service.get_flow_log_collector(flow_log_collector_id).get_result()
            response['region'] = region
            return response

        except ApiException as e:
            logger.error(f"Error getting flow log collector {flow_log_collector_id} in region {region}: {e}")
            raise

    async def analyze_flow_log_collectors(self, region: str, vpc_id: Optional[str] = None) -> Dict[str, Any]:
        """Analyze flow log collectors in a region, grouped by target resource type"""
        try:
            collectors = []
            start = None
            while True:
                page = await self.list_flow_log_collectors(region, vpc_id=vpc_id, limit=100, start=start)
                collectors.extend(page.get('flow_log_collectors', []))
                start = page.get('next_start')
                if not start:
                    break

            active = [c for c in collectors if c.get('active', False)]
            inactive = [c for c in collectors if not c.get('active', False)]

            by_target_type: Dict[str, Any] = {}
            for collector in collectors:
                target = collector.get('target', {})
                resource_type = target.get('resource_type', 'unknown')
                by_target_type.setdefault(resource_type, []).append({
                    'id': collector.get('id'),
                    'name': collector.get('name'),
                    'active': collector.get('active'),
                    'storage_bucket': collector.get('storage_bucket', {}).get('name'),
                    'target_id': target.get('id'),
                    'target_name': target.get('name'),
                    'created_at': collector.get('created_at'),
                    'lifecycle_state': collector.get('lifecycle_state')
                })

            return {
                'region': region,
                'vpc_id': vpc_id,
                'total_collectors': len(collectors),
                'active_count': len(active),
                'inactive_count': len(inactive),
                'collectors_by_target_type': by_target_type,
                'summary': {
                    'active_collectors': [
                        {'id': c.get('id'), 'name': c.get('name'), 'target': c.get('target', {}).get('name')}
                        for c in active
                    ],
                    'inactive_collectors': [
                        {'id': c.get('id'), 'name': c.get('name'), 'target': c.get('target', {}).get('name')}
                        for c in inactive
                    ]
                }
            }

        except ApiException as e:
            logger.error(f"Error analyzing flow log collectors in region {region}: {e}")
            raise

    # ------------------------------------------------------------------
    # Transit Gateway methods
    # ------------------------------------------------------------------

    async def list_transit_gateways(self, limit: Optional[int] = None,
                                    start: Optional[str] = None) -> Dict[str, Any]:
        """List Transit Gateways (global service, not region-scoped). All pages unless limit/start is given."""
        try:
            client = self._get_tgw_client()
            params = {k: v for k, v in {'limit': limit, 'start': start}.items() if v is not None}
            response = fetch_all_pages(client.list_transit_gateways, 'transit_gateways', params)
            gateways = response.get('transit_gateways', [])
            return {
                'transit_gateways': gateways,
                'count': len(gateways),
                'total_count': response.get('total_count', len(gateways)),
                'limit': response.get('limit', limit),
                **next_start_meta(response),
            }
        except ApiException as e:
            logger.error(f"Error listing transit gateways: {e}")
            raise

    async def get_transit_gateway(self, transit_gateway_id: str) -> Dict[str, Any]:
        """Get details for a specific Transit Gateway."""
        try:
            client = self._get_tgw_client()
            return client.get_transit_gateway(transit_gateway_id).get_result()
        except ApiException as e:
            logger.error(f"Error getting transit gateway {transit_gateway_id}: {e}")
            raise

    async def list_transit_gateway_connections(self, transit_gateway_id: str,
                                               name: Optional[str] = None,
                                               limit: Optional[int] = None,
                                               start: Optional[str] = None) -> Dict[str, Any]:
        """List connections for a Transit Gateway. All pages unless limit/start is given."""
        try:
            client = self._get_tgw_client()
            params = {k: v for k, v in {'name': name, 'limit': limit, 'start': start}.items() if v is not None}
            response = fetch_all_pages(
                lambda **p: client.list_transit_gateway_connections(transit_gateway_id=transit_gateway_id, **p),
                'connections', params)
            connections = response.get('connections', [])
            return {
                'transit_gateway_id': transit_gateway_id,
                'connections': connections,
                'count': len(connections),
                'total_count': response.get('total_count', len(connections)),
                'limit': response.get('limit', limit),
                **next_start_meta(response),
            }
        except ApiException as e:
            logger.error(f"Error listing connections for transit gateway {transit_gateway_id}: {e}")
            raise

    async def get_transit_gateway_connection(self, transit_gateway_id: str,
                                             connection_id: str) -> Dict[str, Any]:
        """Get details for a specific Transit Gateway connection."""
        try:
            client = self._get_tgw_client()
            return client.get_transit_gateway_connection(transit_gateway_id, connection_id).get_result()
        except ApiException as e:
            logger.error(f"Error getting connection {connection_id} for transit gateway {transit_gateway_id}: {e}")
            raise

    async def list_vpn_server_routes(self, vpn_server_id: str, region: str, limit: int = 50, start: Optional[str] = None) -> Dict[str, Any]:
        """List routes for a VPN server"""
        try:
            service = self._get_vpc_client(region)
            
            kwargs = {"limit": limit}
            if start:
                kwargs["start"] = start
            
            response = service.list_vpn_server_routes(vpn_server_id, **kwargs).get_result()
            routes = response.get('routes', [])
            
            # Add region context
            for route in routes:
                route['region'] = region
            
            return {
                **next_start_meta(response),
                'vpn_server_id': vpn_server_id,
                'routes': routes,
                'count': len(routes),
                'region': region
            }
            
        except ApiException as e:
            logger.error(f"Error listing VPN server routes for {vpn_server_id} in region {region}: {e}")
            raise

    # ------------------------------------------------------------------
    # Instances (detail), network ACLs, load balancers, endpoint gateways
    # ------------------------------------------------------------------

    async def _fetch_list(self, region: str, method: str, key: str, *args,
                          limit: Optional[int] = None, start: Optional[str] = None,
                          paginated: bool = True, **filters) -> tuple:
        """Call a VPC list API and return (items, meta).

        Without `limit` or `start`, every page is fetched. With either, a single page is
        returned and meta['next_start'] holds the token for the following page (if any).
        Filters whose value is None are not sent to the API. Set `paginated=False` for list
        APIs that return everything in one response and take no limit/start.
        """
        service = self._get_vpc_client(region)
        call = lambda **params: getattr(service, method)(*args, **params)  # noqa: E731
        params = {k: v for k, v in filters.items() if v is not None}

        if paginated:
            if limit is not None:
                params['limit'] = limit
            if start:
                params['start'] = start
            response = fetch_all_pages(call, key, params)
        else:
            response = call(**params).get_result()

        items = response.get(key, [])
        return items, {'total_count': response.get('total_count', len(items)), **next_start_meta(response)}

    async def _list_resources(self, region: str, method: str, key: str, *args,
                              limit: Optional[int] = None, start: Optional[str] = None,
                              paginated: bool = True, **filters) -> Dict[str, Any]:
        """List a resource type; return items under `key` with count/region/pagination metadata."""
        try:
            items, meta = await self._fetch_list(
                region, method, key, *args, limit=limit, start=start, paginated=paginated, **filters)
        except ApiException as e:
            logger.error(f"Error calling {method} in region {region}: {e}")
            raise
        for item in items:
            item['region'] = region
        return {key: items, 'count': len(items), 'region': region, **meta}

    async def _get_resource(self, region: str, method: str, *args) -> Dict[str, Any]:
        """Call a VPC get API and return the resource with its region added."""
        try:
            service = self._get_vpc_client(region)
            response = getattr(service, method)(*args).get_result()
            response['region'] = region
            return response
        except ApiException as e:
            logger.error(f"Error calling {method} in region {region}: {e}")
            raise

    async def _create_resource(self, region: str, method: str, *args, **kwargs) -> Dict[str, Any]:
        """Call a VPC create API and return the new resource with its region added."""
        try:
            response = getattr(self._get_vpc_client(region), method)(*args, **kwargs).get_result()
        except ApiException as e:
            # The message can repeat request values such as a pre-shared key; the server logs it scrubbed.
            logger.error(f"Error calling {method} in region {region}: HTTP {e.status_code}")
            raise
        response['region'] = region
        return response

    async def _change_resource(self, region: str, method: str, *args) -> Optional[Dict[str, Any]]:
        """Call a VPC update, add or delete API; return the resource, or None when the API sends no body."""
        try:
            response = getattr(self._get_vpc_client(region), method)(*args).get_result()
        except ApiException as e:
            logger.error(f"Error calling {method} in region {region}: HTTP {e.status_code}")
            raise
        if isinstance(response, dict):
            response['region'] = region
            return response
        return None

    async def create_vpn_gateway(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a VPN gateway (prototype holds subnet and mode, plus optional name, resource_group)"""
        return await self._create_resource(region, 'create_vpn_gateway', prototype)

    async def update_vpn_gateway(self, vpn_gateway_id: str, region: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        """Update a VPN gateway"""
        return await self._change_resource(region, 'update_vpn_gateway', vpn_gateway_id, patch)

    async def delete_vpn_gateway(self, vpn_gateway_id: str, region: str) -> None:
        """Delete a VPN gateway"""
        await self._change_resource(region, 'delete_vpn_gateway', vpn_gateway_id)

    async def create_vpn_gateway_connection(self, vpn_gateway_id: str, region: str,
                                            prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a connection on a VPN gateway"""
        return await self._create_resource(region, 'create_vpn_gateway_connection', vpn_gateway_id, prototype)

    async def update_vpn_gateway_connection(self, vpn_gateway_id: str, connection_id: str, region: str,
                                            patch: Dict[str, Any]) -> Dict[str, Any]:
        """Update a VPN gateway connection"""
        return await self._change_resource(
            region, 'update_vpn_gateway_connection', vpn_gateway_id, connection_id, patch)

    async def delete_vpn_gateway_connection(self, vpn_gateway_id: str, connection_id: str, region: str) -> None:
        """Delete a VPN gateway connection"""
        await self._change_resource(region, 'delete_vpn_gateway_connection', vpn_gateway_id, connection_id)

    async def add_vpn_gateway_connection_cidr(self, side: str, vpn_gateway_id: str, connection_id: str,
                                              cidr: str, region: str) -> None:
        """Add a local or peer CIDR (side) to a policy-mode connection"""
        await self._change_resource(
            region, f'add_vpn_gateway_connections_{side}_cidr', vpn_gateway_id, connection_id, cidr)

    async def create_vpn_policy(self, kind: str, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create an IKE or IPsec policy (kind is 'ike' or 'ipsec')"""
        return await self._create_resource(region, f'create_{kind}_policy', **prototype)

    async def update_vpn_policy(self, kind: str, policy_id: str, region: str,
                                patch: Dict[str, Any]) -> Dict[str, Any]:
        """Update an IKE or IPsec policy"""
        return await self._change_resource(region, f'update_{kind}_policy', policy_id, patch)

    async def delete_vpn_policy(self, kind: str, policy_id: str, region: str) -> None:
        """Delete an IKE or IPsec policy"""
        await self._change_resource(region, f'delete_{kind}_policy', policy_id)

    async def create_vpc(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a VPC (prototype holds the optional name, resource_group, address_prefix_management, classic_access)"""
        return await self._create_resource(region, 'create_vpc', **prototype)

    async def create_subnet(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a subnet from a prototype (vpc and zone, plus ipv4_cidr_block or total_ipv4_address_count)"""
        return await self._create_resource(region, 'create_subnet', prototype)

    async def create_public_gateway(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a public gateway (prototype holds vpc and zone, plus optional name, resource_group, floating_ip)"""
        return await self._create_resource(region, 'create_public_gateway', **prototype)

    async def create_vpc_address_prefix(self, vpc_id: str, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create an address prefix in a VPC (prototype holds cidr and zone, plus optional name, is_default)"""
        return await self._create_resource(region, 'create_vpc_address_prefix', vpc_id, **prototype)

    async def create_subnet_reserved_ip(self, subnet_id: str, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Reserve an IP in a subnet (prototype may hold name, address, auto_delete)"""
        return await self._create_resource(region, 'create_subnet_reserved_ip', subnet_id, **prototype)

    async def create_instance_network_interface(self, instance_id: str, region: str,
                                                prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Add a network interface to an instance (prototype holds subnet, plus optional name, security_groups, allow_ip_spoofing)"""
        return await self._create_resource(region, 'create_instance_network_interface', instance_id, **prototype)

    async def add_instance_network_interface_floating_ip(self, instance_id: str, network_interface_id: str,
                                                         floating_ip_id: str, region: str) -> Dict[str, Any]:
        """Bind an existing floating IP to an instance network interface"""
        return await self._create_resource(
            region, 'add_instance_network_interface_floating_ip', instance_id, network_interface_id, floating_ip_id)

    async def create_instance(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create an instance from a prototype"""
        return await self._create_resource(region, 'create_instance', prototype)

    async def get_instance(self, instance_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a specific instance"""
        return await self._get_resource(region, 'get_instance', instance_id)

    async def get_subnet(self, subnet_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a subnet"""
        return await self._get_resource(region, 'get_subnet', subnet_id)

    async def get_public_gateway(self, public_gateway_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a public gateway"""
        return await self._get_resource(region, 'get_public_gateway', public_gateway_id)

    async def get_instance_network_interface(self, instance_id: str, network_interface_id: str,
                                             region: str) -> Dict[str, Any]:
        """Get one network interface of an instance"""
        return await self._get_resource(region, 'get_instance_network_interface', instance_id, network_interface_id)

    async def get_instance_network_interface_floating_ip(self, instance_id: str, network_interface_id: str,
                                                         floating_ip_id: str, region: str) -> Dict[str, Any]:
        """Get one floating IP bound to an instance network interface"""
        return await self._get_resource(
            region, 'get_instance_network_interface_floating_ip', instance_id, network_interface_id, floating_ip_id)

    async def get_instance_profile(self, name: str, region: str) -> Dict[str, Any]:
        """Get one instance profile by name"""
        return await self._get_resource(region, 'get_instance_profile', name)

    async def get_region(self, name: str) -> Dict[str, Any]:
        """Get one region by name"""
        # Like list_regions, ask us-south; regions are not region-specific resources
        service = self._get_vpc_client('us-south')
        return service.get_region(name).get_result()

    async def instance_action(self, instance_id: str, region: str, action_type: str,
                              force: bool = False) -> Dict[str, Any]:
        """Start, stop or reboot an instance (action_type: 'start', 'stop' or 'reboot')"""
        try:
            service = self._get_vpc_client(region)
            kwargs = {'force': True} if force else {}
            return service.create_instance_action(instance_id, action_type, **kwargs).get_result()
        except ApiException as e:
            logger.error(f"Error running {action_type} on instance {instance_id} in region {region}: {e}")
            raise

    async def delete_instance(self, instance_id: str, region: str) -> None:
        """Delete an instance"""
        try:
            self._get_vpc_client(region).delete_instance(instance_id)
        except ApiException as e:
            logger.error(f"Error deleting instance {instance_id} in region {region}: {e}")
            raise


    async def _change_tags(self, method: str, resource_crn: str, tags: List[str]) -> Dict[str, Any]:
        """Attach or detach user tags (method: 'attach_tag' or 'detach_tag') on one resource"""
        try:
            response = getattr(self._get_tagging_client(), method)(
                [{'resource_id': resource_crn}], tag_names=tags, tag_type='user').get_result()
        except ApiException as e:
            logger.error(f"Error calling {method} on {resource_crn}: {e}")
            raise
        failed = [r for r in response.get('results', []) if r.get('is_error')]
        if failed:
            raise RuntimeError(f"{method} failed for {resource_crn}: {failed}")
        return response

    async def list_tags(self, tag_type: str = 'user', attached_to: Optional[str] = None,
                        limit: Optional[int] = None, offset: Optional[int] = None) -> Dict[str, Any]:
        """List tag names in the account, or only those attached to the resource `attached_to` (a CRN).

        Without `limit` or `offset` every page is fetched. With either, a single page is returned
        and `next_offset` holds the offset of the following page (if any).
        """
        single_page = limit is not None or offset is not None
        params = {'tag_type': tag_type, 'limit': limit if limit is not None else TAG_PAGE_LIMIT}
        if tag_type == 'service':
            params['account_id'] = await self.get_account_id()  # required by the API for service tags
        if attached_to:
            params['attached_to'] = attached_to
        next_offset = offset or 0
        tags: List[str] = []
        try:
            while True:
                response = self._get_tagging_client().list_tags(offset=next_offset, **params).get_result()
                page = [item['name'] for item in response.get('items', [])]
                tags.extend(page)
                next_offset += len(page)
                total = response.get('total_count', next_offset)
                if single_page or not page or next_offset >= total:
                    break
        except ApiException as e:
            logger.error(f"Error listing {tag_type} tags: {e}")
            raise
        more = {'next_offset': next_offset} if next_offset < total else {}
        return {'tags': tags, 'count': len(tags), 'total_count': total, 'tag_type': tag_type, **more}

    async def list_dns_instances(self, name: Optional[str] = None, limit: Optional[int] = None,
                                 start: Optional[str] = None) -> Dict[str, Any]:
        """List the account's DNS Services instances (the GUID is the instance_id the DNS tools need).

        Without `limit` or `start` every page is fetched; with either, a single page is returned
        and `next_start` holds the token for the following page (if any).
        """
        params = {'resource_id': DNS_SERVICES_RESOURCE_ID, 'name': name, 'limit': limit, 'start': start}
        params = {k: v for k, v in params.items() if v is not None}
        try:
            response = fetch_all_pages(
                self._get_resource_controller_client().list_resource_instances, 'resources', params)
        except ApiException as e:
            logger.error(f"Error listing DNS Services instances: {e}")
            raise
        instances = [
            {
                'guid': r.get('guid'),
                'name': r.get('name'),
                'region_id': r.get('region_id'),
                'state': r.get('state'),
                'resource_group_id': r.get('resource_group_id'),
                'crn': r.get('crn'),
            }
            for r in response.get('resources', [])
        ]
        return {'dns_instances': instances, 'count': len(instances), **next_start_meta(response)}

    async def list_resource_groups(self, name: Optional[str] = None,
                                   default: Optional[bool] = None) -> Dict[str, Any]:
        """List the resource groups of the account that owns the API key"""
        params = {k: v for k, v in {'name': name, 'default': default}.items() if v is not None}
        try:
            response = self._get_resource_manager_client().list_resource_groups(**params).get_result()
        except ApiException as e:
            logger.error(f"Error listing resource groups: {e}")
            raise
        groups = response.get('resources', [])
        return {'resource_groups': groups, 'count': len(groups)}

    async def get_resource_group(self, resource_group_id: str) -> Dict[str, Any]:
        """Get one resource group"""
        try:
            return self._get_resource_manager_client().get_resource_group(resource_group_id).get_result()
        except ApiException as e:
            logger.error(f"Error getting resource group {resource_group_id}: {e}")
            raise

    async def attach_tags(self, resource_crn: str, tags: List[str]) -> Dict[str, Any]:
        """Attach user tags to a resource"""
        return await self._change_tags('attach_tag', resource_crn, tags)

    async def detach_tags(self, resource_crn: str, tags: List[str]) -> Dict[str, Any]:
        """Detach user tags from a resource"""
        return await self._change_tags('detach_tag', resource_crn, tags)

    async def get_floating_ip(self, floating_ip_id: str, region: str) -> Dict[str, Any]:
        """Get a floating IP"""
        return await self._get_resource(region, 'get_floating_ip', floating_ip_id)

    async def create_floating_ip(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Reserve a floating IP from a prototype ({'zone': {'name': ...}} or {'target': {'id': ...}}, plus optional name)"""
        try:
            response = self._get_vpc_client(region).create_floating_ip(prototype).get_result()
        except ApiException as e:
            logger.error(f"Error creating floating IP in region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_floating_ip(self, floating_ip_id: str, region: str) -> None:
        """Release a floating IP"""
        try:
            self._get_vpc_client(region).delete_floating_ip(floating_ip_id)
        except ApiException as e:
            logger.error(f"Error deleting floating IP {floating_ip_id} in region {region}: {e}")
            raise

    async def get_security_group_rule(self, security_group_id: str, rule_id: str, region: str) -> Dict[str, Any]:
        """Get a security group rule"""
        return await self._get_resource(region, 'get_security_group_rule', security_group_id, rule_id)

    async def create_security_group_rule(self, security_group_id: str, region: str,
                                         prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Add a rule to a security group from a rule prototype"""
        try:
            response = self._get_vpc_client(region).create_security_group_rule(
                security_group_id, prototype).get_result()
        except ApiException as e:
            logger.error(f"Error creating rule in security group {security_group_id}, region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_security_group_rule(self, security_group_id: str, rule_id: str, region: str) -> None:
        """Delete a security group rule"""
        try:
            self._get_vpc_client(region).delete_security_group_rule(security_group_id, rule_id)
        except ApiException as e:
            logger.error(f"Error deleting rule {rule_id} of security group {security_group_id}, region {region}: {e}")
            raise

    async def get_volume(self, volume_id: str, region: str) -> Dict[str, Any]:
        """Get a block volume (raw API response)"""
        return await self._get_resource(region, 'get_volume', volume_id)

    async def get_snapshot(self, snapshot_id: str, region: str) -> Dict[str, Any]:
        """Get a snapshot (raw API response)"""
        return await self._get_resource(region, 'get_snapshot', snapshot_id)

    async def create_snapshot(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a snapshot from a prototype ({'source_volume': {'id': ...}, ...})"""
        return await self._create_resource(region, 'create_snapshot', prototype)

    async def create_volume(self, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a volume from a prototype (for example one with a 'source_snapshot')"""
        return await self._create_resource(region, 'create_volume', prototype)

    async def update_snapshot(self, snapshot_id: str, region: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        """Update a snapshot's name and/or user tags"""
        try:
            response = self._get_vpc_client(region).update_snapshot(snapshot_id, patch).get_result()
        except ApiException as e:
            logger.error(f"Error updating snapshot {snapshot_id} in region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_snapshot(self, snapshot_id: str, region: str) -> None:
        """Delete a snapshot"""
        try:
            self._get_vpc_client(region).delete_snapshot(snapshot_id)
        except ApiException as e:
            logger.error(f"Error deleting snapshot {snapshot_id} in region {region}: {e}")
            raise

    async def create_snapshot_clone(self, snapshot_id: str, zone_name: str, region: str) -> Dict[str, Any]:
        """Clone a snapshot into a zone"""
        try:
            response = self._get_vpc_client(region).create_snapshot_clone(snapshot_id, zone_name).get_result()
        except ApiException as e:
            logger.error(f"Error cloning snapshot {snapshot_id} to {zone_name} in region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_snapshot_clone(self, snapshot_id: str, zone_name: str, region: str) -> None:
        """Delete the clone of a snapshot in a zone"""
        try:
            self._get_vpc_client(region).delete_snapshot_clone(snapshot_id, zone_name)
        except ApiException as e:
            logger.error(f"Error deleting clone of snapshot {snapshot_id} in {zone_name}, region {region}: {e}")
            raise

    async def get_share(self, share_id: str, region: str) -> Dict[str, Any]:
        """Get a file share (raw API response)"""
        return await self._get_resource(region, 'get_share', share_id)

    async def get_instance_volume_attachment(self, instance_id: str, attachment_id: str,
                                             region: str) -> Dict[str, Any]:
        """Get a volume attachment of an instance"""
        return await self._get_resource(region, 'get_instance_volume_attachment', instance_id, attachment_id)

    async def update_volume(self, volume_id: str, region: str, patch: Dict[str, Any]) -> Dict[str, Any]:
        """Update a volume (patch may hold capacity, iops, profile, name or user_tags)"""
        try:
            response = self._get_vpc_client(region).update_volume(volume_id, patch).get_result()
        except ApiException as e:
            logger.error(f"Error updating volume {volume_id} in region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def create_instance_volume_attachment(self, instance_id: str, region: str, volume_id: str,
                                                name: Optional[str] = None,
                                                delete_volume_on_instance_delete: Optional[bool] = None
                                                ) -> Dict[str, Any]:
        """Attach an existing volume to an instance"""
        kwargs = {k: v for k, v in (('name', name),
                                    ('delete_volume_on_instance_delete', delete_volume_on_instance_delete))
                  if v is not None}
        try:
            response = self._get_vpc_client(region).create_instance_volume_attachment(
                instance_id, {'id': volume_id}, **kwargs).get_result()
        except ApiException as e:
            logger.error(f"Error attaching volume {volume_id} to instance {instance_id}, region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_instance_volume_attachment(self, instance_id: str, attachment_id: str, region: str) -> None:
        """Detach a volume from an instance"""
        try:
            self._get_vpc_client(region).delete_instance_volume_attachment(instance_id, attachment_id)
        except ApiException as e:
            logger.error(f"Error detaching {attachment_id} from instance {instance_id}, region {region}: {e}")
            raise

    async def create_share_mount_target(self, share_id: str, region: str, prototype: Dict[str, Any]) -> Dict[str, Any]:
        """Create a mount target for a file share from a prototype"""
        try:
            response = self._get_vpc_client(region).create_share_mount_target(share_id, prototype).get_result()
        except ApiException as e:
            logger.error(f"Error creating mount target for share {share_id}, region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_share_mount_target(self, share_id: str, mount_target_id: str, region: str) -> None:
        """Delete a mount target of a file share"""
        try:
            self._get_vpc_client(region).delete_share_mount_target(share_id, mount_target_id)
        except ApiException as e:
            logger.error(f"Error deleting mount target {mount_target_id} of share {share_id}, region {region}: {e}")
            raise

    async def create_share_snapshot(self, share_id: str, region: str, name: Optional[str] = None,
                                    user_tags: Optional[List[str]] = None) -> Dict[str, Any]:
        """Create a snapshot of a file share"""
        kwargs = {k: v for k, v in (('name', name), ('user_tags', user_tags)) if v}
        try:
            response = self._get_vpc_client(region).create_share_snapshot(share_id, **kwargs).get_result()
        except ApiException as e:
            logger.error(f"Error creating snapshot of share {share_id}, region {region}: {e}")
            raise
        response['region'] = region
        return response

    async def delete_share_snapshot(self, share_id: str, snapshot_id: str, region: str) -> None:
        """Delete a snapshot of a file share"""
        try:
            self._get_vpc_client(region).delete_share_snapshot(share_id, snapshot_id)
        except ApiException as e:
            logger.error(f"Error deleting snapshot {snapshot_id} of share {share_id}, region {region}: {e}")
            raise

    async def list_instance_network_interfaces(self, instance_id: str, region: str) -> Dict[str, Any]:
        """List network interfaces of an instance"""
        result = await self._list_resources(
            region, 'list_instance_network_interfaces', 'network_interfaces', instance_id, paginated=False)
        result['instance_id'] = instance_id
        return result

    async def list_subnet_reserved_ips(self, subnet_id: str, region: str, target_id: Optional[str] = None,
                                       target_name: Optional[str] = None,
                                       target_resource_type: Optional[str] = None,
                                       limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List the reserved IPs of a subnet, optionally only those bound to a given target"""
        return await self._list_resources(
            region, 'list_subnet_reserved_ips', 'reserved_ips', subnet_id, limit=limit, start=start,
            target_id=target_id, target_name=target_name, target_resource_type=target_resource_type)

    async def get_subnet_reserved_ip(self, subnet_id: str, reserved_ip_id: str, region: str) -> Dict[str, Any]:
        """Get one reserved IP of a subnet"""
        return await self._get_resource(region, 'get_subnet_reserved_ip', subnet_id, reserved_ip_id)

    async def list_instance_network_interface_ips(self, instance_id: str, network_interface_id: str, region: str,
                                                  limit: Optional[int] = None,
                                                  start: Optional[str] = None) -> Dict[str, Any]:
        """List the reserved IPs of an instance network interface"""
        return await self._list_resources(
            region, 'list_instance_network_interface_ips', 'ips', instance_id, network_interface_id,
            limit=limit, start=start)

    async def get_instance_network_interface_ip(self, instance_id: str, network_interface_id: str, ip_id: str,
                                                region: str) -> Dict[str, Any]:
        """Get one reserved IP of an instance network interface"""
        return await self._get_resource(
            region, 'get_instance_network_interface_ip', instance_id, network_interface_id, ip_id)

    async def list_instance_network_interface_floating_ips(self, instance_id: str, network_interface_id: str,
                                                           region: str) -> Dict[str, Any]:
        """List the floating IPs bound to an instance network interface"""
        return await self._list_resources(
            region, 'list_instance_network_interface_floating_ips', 'floating_ips', instance_id,
            network_interface_id, paginated=False)

    async def list_endpoint_gateway_ips(self, endpoint_gateway_id: str, region: str, limit: Optional[int] = None,
                                        start: Optional[str] = None) -> Dict[str, Any]:
        """List the reserved IPs bound to an endpoint gateway"""
        return await self._list_resources(
            region, 'list_endpoint_gateway_ips', 'ips', endpoint_gateway_id, limit=limit, start=start)

    async def list_virtual_network_interface_floating_ips(self, vni_id: str, region: str,
                                                          limit: Optional[int] = None,
                                                          start: Optional[str] = None) -> Dict[str, Any]:
        """List the floating IPs bound to a virtual network interface"""
        return await self._list_resources(
            region, 'list_network_interface_floating_ips', 'floating_ips', vni_id, limit=limit, start=start)

    async def list_instance_volume_attachments(self, instance_id: str, region: str) -> Dict[str, Any]:
        """List volume attachments of an instance"""
        result = await self._list_resources(
            region, 'list_instance_volume_attachments', 'volume_attachments', instance_id, paginated=False)
        result['instance_id'] = instance_id
        return result

    async def list_network_acls(self, region: str, vpc_id: Optional[str] = None,
                                resource_group_id: Optional[str] = None,
                                limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List network ACLs in a region, optionally filtered by VPC (filtered client-side)"""
        result = await self._list_resources(
            region, 'list_network_acls', 'network_acls',
            limit=limit, start=start, resource_group_id=resource_group_id)
        if vpc_id:
            result['network_acls'] = [a for a in result['network_acls'] if a.get('vpc', {}).get('id') == vpc_id]
            result['count'] = len(result['network_acls'])
            result['vpc_filter'] = vpc_id
        return result

    async def get_network_acl(self, network_acl_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a network ACL, including its rules"""
        return await self._get_resource(region, 'get_network_acl', network_acl_id)

    async def list_network_acl_rules(self, network_acl_id: str, region: str,
                                     direction: Optional[str] = None,
                                     limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List rules of a network ACL"""
        result = await self._list_resources(
            region, 'list_network_acl_rules', 'rules', network_acl_id,
            limit=limit, start=start, direction=direction)
        result['network_acl_id'] = network_acl_id
        return result

    async def list_load_balancers(self, region: str, limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List load balancers in a region"""
        return await self._list_resources(
            region, 'list_load_balancers', 'load_balancers', limit=limit, start=start)

    async def get_load_balancer(self, load_balancer_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a load balancer"""
        return await self._get_resource(region, 'get_load_balancer', load_balancer_id)

    async def list_load_balancer_listeners(self, load_balancer_id: str, region: str) -> Dict[str, Any]:
        """List listeners of a load balancer"""
        result = await self._list_resources(
            region, 'list_load_balancer_listeners', 'listeners', load_balancer_id, paginated=False)
        result['load_balancer_id'] = load_balancer_id
        return result

    async def list_load_balancer_pools(self, load_balancer_id: str, region: str) -> Dict[str, Any]:
        """List pools of a load balancer"""
        result = await self._list_resources(
            region, 'list_load_balancer_pools', 'pools', load_balancer_id, paginated=False)
        result['load_balancer_id'] = load_balancer_id
        return result

    async def list_load_balancer_pool_members(self, load_balancer_id: str, pool_id: str, region: str) -> Dict[str, Any]:
        """List members of a load balancer pool"""
        result = await self._list_resources(
            region, 'list_load_balancer_pool_members', 'members', load_balancer_id, pool_id, paginated=False)
        result['load_balancer_id'] = load_balancer_id
        result['pool_id'] = pool_id
        return result

    async def list_load_balancer_listener_policies(self, load_balancer_id: str, listener_id: str,
                                                   region: str) -> Dict[str, Any]:
        """List the policies of a load balancer listener"""
        result = await self._list_resources(
            region, 'list_load_balancer_listener_policies', 'policies', load_balancer_id, listener_id,
            paginated=False)
        result['load_balancer_id'] = load_balancer_id
        result['listener_id'] = listener_id
        return result

    async def get_load_balancer_listener_policy(self, load_balancer_id: str, listener_id: str, policy_id: str,
                                                region: str) -> Dict[str, Any]:
        """Get one policy of a load balancer listener"""
        return await self._get_resource(
            region, 'get_load_balancer_listener_policy', load_balancer_id, listener_id, policy_id)

    async def list_load_balancer_listener_policy_rules(self, load_balancer_id: str, listener_id: str,
                                                       policy_id: str, region: str) -> Dict[str, Any]:
        """List the rules of a load balancer listener policy"""
        result = await self._list_resources(
            region, 'list_load_balancer_listener_policy_rules', 'rules', load_balancer_id, listener_id,
            policy_id, paginated=False)
        result['load_balancer_id'] = load_balancer_id
        result['listener_id'] = listener_id
        result['policy_id'] = policy_id
        return result

    async def get_load_balancer_listener_policy_rule(self, load_balancer_id: str, listener_id: str,
                                                     policy_id: str, rule_id: str, region: str) -> Dict[str, Any]:
        """Get one rule of a load balancer listener policy"""
        return await self._get_resource(
            region, 'get_load_balancer_listener_policy_rule', load_balancer_id, listener_id, policy_id, rule_id)

    async def list_load_balancer_profiles(self, region: str, limit: Optional[int] = None,
                                          start: Optional[str] = None) -> Dict[str, Any]:
        """List the load balancer profiles available in a region"""
        return await self._list_resources(
            region, 'list_load_balancer_profiles', 'profiles', limit=limit, start=start)

    async def get_load_balancer_profile(self, name: str, region: str) -> Dict[str, Any]:
        """Get one load balancer profile by name"""
        return await self._get_resource(region, 'get_load_balancer_profile', name)

    async def list_endpoint_gateways(self, region: str, vpc_id: Optional[str] = None,
                                     name: Optional[str] = None,
                                     resource_group_id: Optional[str] = None,
                                     limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List endpoint gateways (virtual private endpoints) in a region"""
        return await self._list_resources(
            region, 'list_endpoint_gateways', 'endpoint_gateways',
            limit=limit, start=start, vpc_id=vpc_id, name=name, resource_group_id=resource_group_id)

    async def get_endpoint_gateway(self, endpoint_gateway_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about an endpoint gateway"""
        return await self._get_resource(region, 'get_endpoint_gateway', endpoint_gateway_id)

    async def list_ssh_keys(self, region: str, resource_group_id: Optional[str] = None,
                            limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List SSH keys in a region"""
        return await self._list_resources(
            region, 'list_keys', 'keys', limit=limit, start=start, resource_group_id=resource_group_id)

    async def get_ssh_key(self, key_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about an SSH key"""
        return await self._get_resource(region, 'get_key', key_id)

    async def list_region_zones(self, region: str) -> Dict[str, Any]:
        """List the zones of a region"""
        return await self._list_resources(region, 'list_region_zones', 'zones', region, paginated=False)

    async def get_region_zone(self, region: str, zone_name: str) -> Dict[str, Any]:
        """Get one zone of a region"""
        return await self._get_resource(region, 'get_region_zone', region, zone_name)

    async def list_operating_systems(self, region: str, limit: Optional[int] = None,
                                     start: Optional[str] = None) -> Dict[str, Any]:
        """List the operating systems available in a region"""
        return await self._list_resources(region, 'list_operating_systems', 'operating_systems',
                                          limit=limit, start=start)

    async def get_operating_system(self, region: str, name: str) -> Dict[str, Any]:
        """Get one operating system by name"""
        return await self._get_resource(region, 'get_operating_system', name)

    async def list_vpc_address_prefixes(self, vpc_id: str, region: str, limit: Optional[int] = None,
                                        start: Optional[str] = None) -> Dict[str, Any]:
        """List the address prefixes of a VPC"""
        return await self._list_resources(region, 'list_vpc_address_prefixes', 'address_prefixes', vpc_id,
                                          limit=limit, start=start)

    async def get_vpc_address_prefix(self, vpc_id: str, address_prefix_id: str, region: str) -> Dict[str, Any]:
        """Get one address prefix of a VPC"""
        return await self._get_resource(region, 'get_vpc_address_prefix', vpc_id, address_prefix_id)

    async def list_images(self, region: str, visibility: Optional[str] = 'private',
                          name: Optional[str] = None, status: Optional[str] = None,
                          resource_group_id: Optional[str] = None,
                          limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List images in a region (private images by default; use visibility='public' for stock images)"""
        return await self._list_resources(
            region, 'list_images', 'images', limit=limit, start=start, visibility=visibility,
            name=name, status=status, resource_group_id=resource_group_id)

    async def get_image(self, image_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about an image"""
        return await self._get_resource(region, 'get_image', image_id)

    async def list_placement_groups(self, region: str, limit: Optional[int] = None,
                                    start: Optional[str] = None) -> Dict[str, Any]:
        """List placement groups in a region"""
        return await self._list_resources(
            region, 'list_placement_groups', 'placement_groups', limit=limit, start=start)

    async def get_placement_group(self, placement_group_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a placement group"""
        return await self._get_resource(region, 'get_placement_group', placement_group_id)

    async def list_dedicated_host_groups(self, region: str, zone_name: Optional[str] = None,
                                         name: Optional[str] = None,
                                         resource_group_id: Optional[str] = None,
                                         limit: Optional[int] = None,
                                         start: Optional[str] = None) -> Dict[str, Any]:
        """List dedicated host groups in a region"""
        return await self._list_resources(
            region, 'list_dedicated_host_groups', 'groups', limit=limit, start=start,
            zone_name=zone_name, name=name, resource_group_id=resource_group_id)

    async def list_dedicated_hosts(self, region: str, dedicated_host_group_id: Optional[str] = None,
                                   zone_name: Optional[str] = None, name: Optional[str] = None,
                                   resource_group_id: Optional[str] = None,
                                   limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List dedicated hosts in a region"""
        return await self._list_resources(
            region, 'list_dedicated_hosts', 'dedicated_hosts', limit=limit, start=start,
            dedicated_host_group_id=dedicated_host_group_id, zone_name=zone_name, name=name,
            resource_group_id=resource_group_id)

    async def get_dedicated_host(self, dedicated_host_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a dedicated host"""
        return await self._get_resource(region, 'get_dedicated_host', dedicated_host_id)

    async def list_bare_metal_servers(self, region: str, vpc_id: Optional[str] = None,
                                      name: Optional[str] = None, resource_group_id: Optional[str] = None,
                                      limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List bare metal servers in a region"""
        return await self._list_resources(
            region, 'list_bare_metal_servers', 'bare_metal_servers', limit=limit, start=start,
            vpc_id=vpc_id, name=name, resource_group_id=resource_group_id)

    async def get_bare_metal_server(self, bare_metal_server_id: str, region: str) -> Dict[str, Any]:
        """Get detailed information about a bare metal server"""
        return await self._get_resource(region, 'get_bare_metal_server', bare_metal_server_id)

    async def _dns_call(self, method: str, key: str, *args, limit: Optional[int] = None,
                        offset: Optional[int] = None, **filters) -> Dict[str, Any]:
        """Call a DNS Services list API (offset pagination).

        Without `limit` or `offset`, every page is fetched. With either, one page is returned
        and 'next_offset' is set when more results exist.
        """
        try:
            client = self._get_dns_client()
            single_page = limit is not None or offset is not None
            params = {k: v for k, v in filters.items() if v is not None}
            params['limit'] = limit if limit is not None else DNS_PAGE_LIMIT
            params['offset'] = offset or 0

            items: List[Dict[str, Any]] = []
            while True:
                response = getattr(client, method)(*args, **params).get_result()
                page = response.get(key, [])
                items.extend(page)
                total = response.get('total_count', len(items))
                next_offset = params['offset'] + len(page)
                if single_page or not page or next_offset >= total:
                    break
                params['offset'] = next_offset

            result = {key: items, 'count': len(items), 'total_count': total}
            if single_page and page and next_offset < total:
                result['next_offset'] = next_offset
            return result
        except ApiException as e:
            logger.error(f"Error calling DNS Services {method}: {e}")
            raise

    async def list_dns_zones(self, instance_id: str, vpc_id: Optional[str] = None,
                             limit: Optional[int] = None, offset: Optional[int] = None) -> Dict[str, Any]:
        """List DNS zones in a DNS Services instance (global service, not region-scoped)"""
        result = await self._dns_call(
            'list_dnszones', 'dnszones', instance_id, limit=limit, offset=offset, vpc_id=vpc_id)
        result['instance_id'] = instance_id
        return result

    async def get_dns_zone(self, instance_id: str, zone_id: str) -> Dict[str, Any]:
        """Get a DNS zone"""
        try:
            return self._get_dns_client().get_dnszone(instance_id, zone_id).get_result()
        except ApiException as e:
            logger.error(f"Error getting DNS zone {zone_id}: {e}")
            raise

    async def list_dns_records(self, instance_id: str, zone_id: str, type: Optional[str] = None,
                               name: Optional[str] = None, limit: Optional[int] = None,
                               offset: Optional[int] = None) -> Dict[str, Any]:
        """List resource records in a DNS zone"""
        result = await self._dns_call(
            'list_resource_records', 'resource_records', instance_id, zone_id,
            limit=limit, offset=offset, type=type, name=name)
        result['instance_id'] = instance_id
        result['zone_id'] = zone_id
        return result

    async def analyze_unused_resources(self, region: str, vpc_id: Optional[str] = None) -> Dict[str, Any]:
        """Find unused or orphaned resources in a region that add cost or clutter.

        Checks: unattached volumes, unbound floating IPs, stopped instances, subnets with no
        reserved IPs (nothing is using them), public gateways not attached to any subnet,
        network ACLs not attached to any subnet and security groups with no targets. Default
        network ACLs and security groups are ignored. `vpc_id` limits the subnet, instance,
        gateway, ACL and security group checks; volumes and floating IPs are not tied to a
        VPC and are always checked region-wide.
        """
        vpcs, _ = await self._fetch_list(region, 'list_vpcs', 'vpcs')
        defaults = set()
        for vpc in vpcs:
            defaults.add(vpc.get('default_network_acl', {}).get('id'))
            defaults.add(vpc.get('default_security_group', {}).get('id'))

        def in_vpc(resource: Dict[str, Any]) -> bool:
            return not vpc_id or resource.get('vpc', {}).get('id') == vpc_id

        volumes, _ = await self._fetch_list(
            region, 'list_volumes', 'volumes', attachment_state='unattached')
        unattached_volumes = [{
            'id': v['id'], 'name': v.get('name'), 'capacity_gb': v.get('capacity', 0),
            'profile': v.get('profile', {}).get('name'), 'zone': v.get('zone', {}).get('name'),
            'created_at': v.get('created_at')
        } for v in volumes]

        floating_ips, _ = await self._fetch_list(region, 'list_floating_ips', 'floating_ips')
        unbound_floating_ips = [{
            'id': f['id'], 'name': f.get('name'), 'address': f.get('address'),
            'zone': f.get('zone', {}).get('name'), 'created_at': f.get('created_at')
        } for f in floating_ips if not f.get('target')]

        instances, _ = await self._fetch_list(region, 'list_instances', 'instances', vpc_id=vpc_id)
        stopped_instances = [{
            'id': i['id'], 'name': i.get('name'), 'profile': i.get('profile', {}).get('name'),
            'zone': i.get('zone', {}).get('name'), 'vpc': i.get('vpc', {}).get('name'),
            'created_at': i.get('created_at')
        } for i in instances if i.get('status') == 'stopped']

        subnets, _ = await self._fetch_list(region, 'list_subnets', 'subnets', vpc_id=vpc_id)
        empty_subnets = []
        for subnet in subnets:
            _, meta = await self._fetch_list(
                region, 'list_subnet_reserved_ips', 'reserved_ips', subnet['id'], limit=1)
            if meta['total_count'] == 0:
                empty_subnets.append({
                    'id': subnet['id'], 'name': subnet.get('name'), 'cidr': subnet.get('ipv4_cidr_block'),
                    'zone': subnet.get('zone', {}).get('name'), 'vpc': subnet.get('vpc', {}).get('name')
                })

        used_gateway_ids = {s['public_gateway']['id'] for s in subnets if s.get('public_gateway')}
        gateways, _ = await self._fetch_list(region, 'list_public_gateways', 'public_gateways')
        unused_public_gateways = [{
            'id': g['id'], 'name': g.get('name'), 'zone': g.get('zone', {}).get('name'),
            'vpc': g.get('vpc', {}).get('name'), 'floating_ip': g.get('floating_ip', {}).get('address')
        } for g in gateways if in_vpc(g) and g['id'] not in used_gateway_ids]

        acls, _ = await self._fetch_list(region, 'list_network_acls', 'network_acls')
        unused_network_acls = [{
            'id': a['id'], 'name': a.get('name'), 'vpc': a.get('vpc', {}).get('name')
        } for a in acls if in_vpc(a) and a['id'] not in defaults and not a.get('subnets')]

        groups, _ = await self._fetch_list(
            region, 'list_security_groups', 'security_groups', vpc_id=vpc_id)
        unused_security_groups = [{
            'id': g['id'], 'name': g.get('name'), 'vpc': g.get('vpc', {}).get('name')
        } for g in groups if g['id'] not in defaults and not g.get('targets')]

        findings = {
            'unattached_volumes': unattached_volumes,
            'unbound_floating_ips': unbound_floating_ips,
            'stopped_instances': stopped_instances,
            'empty_subnets': empty_subnets,
            'unused_public_gateways': unused_public_gateways,
            'unused_network_acls': unused_network_acls,
            'unused_security_groups': unused_security_groups,
        }
        return {
            'region': region,
            'vpc_filter': vpc_id,
            'summary': {
                **{name: len(items) for name, items in findings.items()},
                'unattached_volume_capacity_gb': sum(v['capacity_gb'] for v in unattached_volumes),
                'total_findings': sum(len(items) for items in findings.values()),
            },
            'findings': findings,
            'notes': [
                'Unattached volumes, unbound floating IPs and unused public gateways are billed '
                'while idle; stopped instances still incur boot volume costs.',
                'Review each finding before deleting: a resource may be intentionally kept '
                '(for example a volume or gateway reserved for failover).',
            ],
        }


    # ------------------------------------------------------------------
    # Backup policy, file share and snapshot details
    # ------------------------------------------------------------------

    async def get_backup_policy(self, backup_policy_id: str, region: str) -> Dict[str, Any]:
        """Get a backup policy"""
        return await self._get_resource(region, 'get_backup_policy', backup_policy_id)

    async def get_backup_policy_plan(self, backup_policy_id: str, plan_id: str, region: str) -> Dict[str, Any]:
        """Get a plan of a backup policy"""
        return await self._get_resource(region, 'get_backup_policy_plan', backup_policy_id, plan_id)

    async def get_backup_policy_job(self, backup_policy_id: str, job_id: str, region: str) -> Dict[str, Any]:
        """Get a job of a backup policy"""
        return await self._get_resource(region, 'get_backup_policy_job', backup_policy_id, job_id)

    async def list_share_mount_targets(self, share_id: str, region: str, name: Optional[str] = None,
                                       limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List mount targets of a file share"""
        result = await self._list_resources(
            region, 'list_share_mount_targets', 'mount_targets', share_id,
            limit=limit, start=start, name=name)
        result['share_id'] = share_id
        return result

    async def get_share_mount_target(self, share_id: str, mount_target_id: str, region: str) -> Dict[str, Any]:
        """Get a mount target of a file share"""
        return await self._get_resource(region, 'get_share_mount_target', share_id, mount_target_id)

    async def list_share_snapshots(self, share_id: str, region: str, backup_policy_plan_id: Optional[str] = None,
                                   name: Optional[str] = None, limit: Optional[int] = None,
                                   start: Optional[str] = None) -> Dict[str, Any]:
        """List snapshots of a file share"""
        result = await self._list_resources(
            region, 'list_share_snapshots', 'snapshots', share_id, limit=limit, start=start,
            backup_policy_plan_id=backup_policy_plan_id, name=name)
        result['share_id'] = share_id
        return result

    async def get_share_snapshot(self, share_id: str, snapshot_id: str, region: str) -> Dict[str, Any]:
        """Get a snapshot of a file share"""
        return await self._get_resource(region, 'get_share_snapshot', share_id, snapshot_id)

    async def get_share_source(self, share_id: str, region: str) -> Dict[str, Any]:
        """Get the source share of a replica file share"""
        return await self._get_resource(region, 'get_share_source', share_id)

    async def list_share_accessor_bindings(self, share_id: str, region: str,
                                           limit: Optional[int] = None, start: Optional[str] = None) -> Dict[str, Any]:
        """List the accessor bindings of a file share (shares that access it across accounts)"""
        result = await self._list_resources(
            region, 'list_share_accessor_bindings', 'accessor_bindings', share_id, limit=limit, start=start)
        result['share_id'] = share_id
        return result

    async def get_share_profile(self, name: str, region: str) -> Dict[str, Any]:
        """Get a file share profile"""
        return await self._get_resource(region, 'get_share_profile', name)

    async def get_volume_profile(self, name: str, region: str) -> Dict[str, Any]:
        """Get a block volume profile"""
        return await self._get_resource(region, 'get_volume_profile', name)

    async def list_snapshot_clones(self, snapshot_id: str, region: str) -> Dict[str, Any]:
        """List the zones a snapshot has been cloned to"""
        result = await self._list_resources(region, 'list_snapshot_clones', 'clones', snapshot_id, paginated=False)
        result['snapshot_id'] = snapshot_id
        return result

    async def get_snapshot_clone(self, snapshot_id: str, zone_name: str, region: str) -> Dict[str, Any]:
        """Get the clone of a snapshot in a zone"""
        return await self._get_resource(region, 'get_snapshot_clone', snapshot_id, zone_name)

    async def list_snapshot_consistency_groups(
            self, region: str, resource_group_id: Optional[str] = None, name: Optional[str] = None,
            backup_policy_plan_id: Optional[str] = None, limit: Optional[int] = None,
            start: Optional[str] = None) -> Dict[str, Any]:
        """List snapshot consistency groups (snapshots taken together across the volumes of an instance)"""
        return await self._list_resources(
            region, 'list_snapshot_consistency_groups', 'snapshot_consistency_groups', limit=limit, start=start,
            resource_group_id=resource_group_id, name=name, backup_policy_plan_id=backup_policy_plan_id)

    async def get_snapshot_consistency_group(self, consistency_group_id: str, region: str) -> Dict[str, Any]:
        """Get a snapshot consistency group"""
        return await self._get_resource(region, 'get_snapshot_consistency_group', consistency_group_id)

    # ------------------------------------------------------------------
    # Backup coverage and orphaned snapshot analysis
    # ------------------------------------------------------------------

    async def analyze_backup_coverage(self, region: str) -> Dict[str, Any]:
        """Find volumes and file shares that no backup policy applies to.

        A backup policy applies to resources of its `match_resource_type` that carry at least one
        of its `match_user_tags` (tags compared case-insensitively). Policies that match
        instances cannot be evaluated: the VPC API does not expose user tags on instances.
        """
        policies, _ = await self._fetch_list(region, 'list_backup_policies', 'backup_policies')
        report: Dict[str, Any] = {'region': region, 'backup_policy_count': len(policies)}

        for resource_type, method, key in (('volume', 'list_volumes', 'volumes'), ('share', 'list_shares', 'shares')):
            by_tag: Dict[str, List[str]] = {}
            for policy in policies:
                if policy.get('match_resource_type') == resource_type:
                    for tag in policy.get('match_user_tags', []):
                        by_tag.setdefault(tag.lower(), []).append(policy.get('name') or policy['id'])

            resources, _ = await self._fetch_list(region, method, key)
            covered, uncovered = [], []
            for resource in resources:
                tags = {t.lower() for t in resource.get('user_tags', [])}
                policy_names = sorted({name for tag in tags for name in by_tag.get(tag, [])})
                entry = {
                    'id': resource['id'], 'name': resource.get('name'),
                    'zone': resource.get('zone', {}).get('name'), 'user_tags': resource.get('user_tags', []),
                }
                if resource_type == 'volume':
                    entry['capacity_gb'] = resource.get('capacity', 0)
                    entry['attachment_state'] = resource.get('attachment_state')
                else:
                    entry['size_gb'] = resource.get('size', 0)
                if policy_names:
                    covered.append({**entry, 'backup_policies': policy_names})
                else:
                    uncovered.append(entry)
            report[key] = {
                'total': len(resources),
                'covered': len(covered),
                'uncovered': len(uncovered),
                'policies': sorted({n for names in by_tag.values() for n in names}),
                'uncovered_resources': uncovered,
            }

        instance_policies = [p.get('name') or p['id'] for p in policies if p.get('match_resource_type') == 'instance']
        report['instance_policies_not_evaluated'] = instance_policies
        report['notes'] = [
            'A resource is covered when it has at least one user tag listed in a matching policy.',
            'Coverage is based on tags, not on whether a backup actually succeeded: check '
            'list_backup_policy_jobs for failed jobs.',
        ]
        if instance_policies:
            report['notes'].append(
                'Instance-type policies are listed but not evaluated: the VPC API does not expose '
                'user tags on instances.')
        return report

    async def analyze_orphaned_snapshots(self, region: str, min_age_days: int = 90) -> Dict[str, Any]:
        """Find manual snapshots that are probably leftovers.

        Snapshots created by backup policy plans are excluded because their retention is managed
        by the plan. Of the remaining (manual) snapshots, `orphaned` ones have a deleted source
        volume and `old` ones (source volume still exists) are older than `min_age_days`.
        Sizes are the snapshot's logical size in GB; snapshots are incremental, so the
        billed amount is usually lower.
        """
        policies, _ = await self._fetch_list(region, 'list_backup_policies', 'backup_policies')
        backup_snapshot_ids = set()
        for policy in policies:
            for plan in policy.get('plans', []):
                snapshots, _ = await self._fetch_list(
                    region, 'list_snapshots', 'snapshots', backup_policy_plan_id=plan['id'])
                backup_snapshot_ids.update(s['id'] for s in snapshots)

        snapshots, _ = await self._fetch_list(region, 'list_snapshots', 'snapshots')
        now = datetime.now(timezone.utc)
        orphaned, old = [], []
        for snapshot in snapshots:
            if snapshot['id'] in backup_snapshot_ids:
                continue
            created = datetime.fromisoformat(snapshot['created_at'].replace('Z', '+00:00'))
            age_days = (now - created).days
            source = snapshot.get('source_volume') or {}
            entry = {
                'id': snapshot['id'], 'name': snapshot.get('name'), 'size_gb': snapshot.get('size', 0),
                'created_at': snapshot['created_at'], 'age_days': age_days,
                'source_volume': source.get('name'), 'user_tags': snapshot.get('user_tags', []),
            }
            if source.get('deleted'):
                orphaned.append(entry)
            elif age_days >= min_age_days:
                old.append(entry)

        return {
            'region': region,
            'min_age_days': min_age_days,
            'summary': {
                'total_snapshots': len(snapshots),
                'backup_policy_snapshots_excluded': len(backup_snapshot_ids),
                'orphaned': len(orphaned),
                'orphaned_size_gb': sum(e['size_gb'] for e in orphaned),
                'old': len(old),
                'old_size_gb': sum(e['size_gb'] for e in old),
            },
            'orphaned_snapshots': orphaned,
            'old_snapshots': old,
            'notes': [
                'Orphaned snapshots are manual snapshots whose source volume has been deleted; they '
                'may be the only remaining copy of that data.',
                'Review each snapshot before deleting: it may be kept on purpose (for example a '
                'golden image or restore point).',
            ],
        }


# Convenience functions for backward compatibility and ease of use
async def create_vpc_manager(api_key: str) -> VPCManager:
    """Create a VPC manager instance with API key authentication"""
    authenticator = IAMAuthenticator(apikey=api_key)
    return VPCManager(authenticator)


def analyze_security_rule_risk(rule: Dict[str, Any]) -> Dict[str, Any]:
    """Analyze a single security group rule for potential risks"""
    risk_factors = []
    risk_level = "low"
    
    if rule.get('direction') == 'inbound':
        # Check for overly permissive source
        remote = rule.get('remote', {})
        if isinstance(remote, dict) and remote.get('cidr_block') == '0.0.0.0/0':
            risk_factors.append("Source allows traffic from anywhere (0.0.0.0/0)")
            risk_level = "high"
        
        # Check for commonly attacked ports
        protocol = rule.get('protocol')
        port_min = rule.get('port_min', 0)
        port_max = rule.get('port_max', 65535)
        
        risky_ports = {
            22: "SSH",
            23: "Telnet",
            3389: "RDP",
            1433: "SQL Server",
            3306: "MySQL",
            5432: "PostgreSQL",
            21: "FTP",
            25: "SMTP"
        }
        
        for port, service in risky_ports.items():
            if port_min <= port <= port_max and protocol == 'tcp':
                risk_factors.append(f"Exposes {service} (port {port})")
                if port in [22, 23, 3389] and risk_level != "high":
                    risk_level = "medium"
        
        # Check for wide port ranges
        if port_max - port_min > 1000:
            risk_factors.append(f"Very wide port range ({port_min}-{port_max})")
            if risk_level == "low":
                risk_level = "medium"
    
    return {
        'rule_id': rule.get('id'),
        'risk_level': risk_level,
        'risk_factors': risk_factors,
        'protocol': rule.get('protocol'),
        'direction': rule.get('direction'),
        'port_range': f"{rule.get('port_min', 'any')}-{rule.get('port_max', 'any')}" if rule.get('port_min') else "all"
    }


def analyze_backup_policy_health(policy: Dict[str, Any], jobs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Analyze the health of a backup policy based on its configuration and recent jobs"""
    health_score = 100
    issues = []
    recommendations = []
    
    # Check policy state
    if policy.get('lifecycle_state') != 'stable':
        health_score -= 30
        issues.append(f"Policy is in {policy.get('lifecycle_state', 'unknown')} state")
        recommendations.append("Ensure policy is in stable state")
    
    # Check if there are any jobs
    if not jobs:
        health_score -= 40
        issues.append("No backup jobs found")
        recommendations.append("Verify that backup schedules are active and resources are attached")
    else:
        # Check recent job failures
        recent_jobs = jobs[:10]  # Last 10 jobs
        failed_jobs = [j for j in recent_jobs if j.get('status') == 'failed']
        
        if failed_jobs:
            failure_rate = len(failed_jobs) / len(recent_jobs)
            if failure_rate > 0.5:
                health_score -= 30
                issues.append(f"High failure rate: {len(failed_jobs)}/{len(recent_jobs)} recent jobs failed")
                recommendations.append("Investigate job failures and fix underlying issues")
            elif failure_rate > 0.2:
                health_score -= 15
                issues.append(f"Some recent failures: {len(failed_jobs)}/{len(recent_jobs)} recent jobs failed")
                recommendations.append("Monitor job failures and address any issues")
        
        # Check job frequency
        if len(recent_jobs) < 5:
            health_score -= 10
            issues.append("Few recent backup jobs")
            recommendations.append("Consider increasing backup frequency if appropriate")
        
        # Check for very old last job
        if recent_jobs:
            try:
                last_job_date = datetime.fromisoformat(recent_jobs[0]['created_at'].replace('Z', '+00:00'))
                days_ago = (datetime.now().astimezone() - last_job_date).days
                
                if days_ago > 7:
                    health_score -= 20
                    issues.append(f"Last backup job was {days_ago} days ago")
                    recommendations.append("Check if backup schedule is still active")
                elif days_ago > 3:
                    health_score -= 10
                    issues.append(f"Last backup job was {days_ago} days ago")
            except Exception:
                pass  # Skip date analysis if parsing fails
    
    # Determine overall health status
    if health_score >= 80:
        status = "healthy"
    elif health_score >= 60:
        status = "warning"
    else:
        status = "critical"
    
    return {
        'health_score': max(0, health_score),
        'status': status,
        'issues': issues,
        'recommendations': recommendations,
        'analysis_timestamp': datetime.now().isoformat()
    }
