# -*- coding: utf-8 -*-
################################################################################
#
#    AllyRoot Tech
#
#    Copyright (C) 2026-TODAY AllyRoot Tech (info@allyroottech.com).
#
#    You can modify it under the terms of the GNU LESSER
#    GENERAL PUBLIC LICENSE (LGPL v3), Version 3.
#
#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU LESSER GENERAL PUBLIC LICENSE (LGPL v3) for more details.
#
#    You should have received a copy of the GNU LESSER GENERAL PUBLIC LICENSE
#    (LGPL v3) along with this program.
#    If not, see <http://www.gnu.org/licenses/>.
#
################################################################################

from lxml import etree

from odoo.fields import Command
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import convert_file

MODULE = 'sale_ready_to_invoice_dashboard'
SEE_ALL = f'{MODULE}.group_ready_to_invoice_see_all'
PRIVILEGE = f'{MODULE}.res_groups_privilege_ready_to_invoice'
SECURITY_FILE = 'security/sale_ready_to_invoice_security.xml'


@tagged('post_install', '-at_install')
class TestSeeAllOnUserForm(TransactionCase):
    """The "See All Salespersons" group must be grantable from the user
    form's Access Rights tab, which in Odoo 19 only lists groups that belong
    to a res.groups.privilege (rendered as one selection per privilege);
    privilege-less groups only appear as debug-mode "Extra Rights" booleans."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.group = cls.env.ref(SEE_ALL)
        cls.privilege = cls.env.ref(PRIVILEGE)
        cls.salesman = new_test_user(cls.env, 'rti_form_salesman', groups='sales_team.group_sale_salesman')

    def test_group_has_privilege_under_sales(self):
        self.assertEqual(self.group.privilege_id, self.privilege)
        self.assertEqual(self.privilege.category_id, self.env.ref('base.module_category_sales'))
        self.assertEqual(self.privilege.name, 'Ready to Invoice')
        self.assertEqual(self.privilege.placeholder, 'No', "the 'not granted' option")
        self.assertEqual(self.privilege.group_ids, self.group, "single option besides 'No'")
        self.assertEqual(self.group.full_name, 'Ready to Invoice / See All Salespersons')
        # semantics unchanged: no implied groups, widening done by the ir.rule
        self.assertFalse(self.group.implied_ids)
        self.assertEqual(self.env.ref(f'{MODULE}.sale_order_ready_to_invoice_rule_see_all').groups, self.group)

    def test_user_form_exposes_privilege_selection(self):
        admin = self.env.ref('base.user_admin')
        Users = self.env['res.users'].with_user(admin)
        form = self.env.ref('base.view_users_form')
        views = Users.get_views([(form.id, 'form')])
        arch = etree.fromstring(views['views']['form']['arch'])
        widgets = arch.xpath("//page[@name='access_rights']//field[@name='group_ids'][@widget='res_user_group_ids']")
        self.assertTrue(widgets, "access rights widget is on the user form")

        # Data the widget turns into one selection field per privilege,
        # grouped by category (see res_user_group_ids_field.js).
        # (JSON field: object keys come back as strings)
        hierarchy = Users.browse(self.salesman.id).web_read({'view_group_hierarchy': {}})[0]['view_group_hierarchy']
        sales = next(c for c in hierarchy['categories'] if c['id'] == self.env.ref('base.module_category_sales').id)
        self.assertIn(self.privilege.id, sales['privilege_ids'], "shown in the Sales section")
        self.assertLess(sales['privilege_ids'].index(self.env.ref('sales_team.res_groups_privilege_sales').id),
                        sales['privilege_ids'].index(self.privilege.id), "listed after the main Sales right")
        privilege = hierarchy['privileges'][str(self.privilege.id)]
        self.assertEqual((privilege['name'], privilege['placeholder']), ('Ready to Invoice', 'No'))
        self.assertEqual(privilege['group_ids'], [self.group.id])
        self.assertEqual(hierarchy['groups'][str(self.group.id)]['name'], 'See All Salespersons')
        self.assertEqual(hierarchy['groups'][str(self.group.id)]['privilege_id'], self.privilege.id,
                         "not relegated to the debug-only 'Extra Rights' booleans")

    def test_assign_through_access_rights_field(self):
        admin = self.env.ref('base.user_admin')
        user = self.salesman.with_user(admin)
        self.assertFalse(user.has_group(SEE_ALL))
        # The widget saves the whole selection as a single SET command.
        user.web_save({'group_ids': [Command.set(user.group_ids.ids + [self.group.id])]}, {'group_ids': {}})
        self.assertTrue(self.salesman.has_group(SEE_ALL))
        self.assertTrue(self.salesman.has_group('sales_team.group_sale_salesman'))
        # back to "No"
        user.web_save({'group_ids': [Command.set((user.group_ids - self.group).ids)]}, {'group_ids': {}})
        self.assertFalse(self.salesman.has_group(SEE_ALL))

    def test_upgrade_keeps_members_and_xmlid(self):
        self.salesman.group_ids += self.group
        group_id = self.group.id
        # simulate the pre-fix (privilege-less) definition, then upgrade (-u)
        self.group.write({'privilege_id': False, 'name': 'Ready to Invoice: See All Salespersons'})
        convert_file(self.env, MODULE, SECURITY_FILE, {}, mode='update', noupdate=False)
        group = self.env.ref(SEE_ALL)
        self.assertEqual(group.id, group_id, "same record, same xmlid")
        self.assertEqual(group.privilege_id, self.privilege)
        self.assertEqual(group.name, 'See All Salespersons')
        self.assertIn(self.salesman, group.user_ids)
        self.assertTrue(self.salesman.has_group(SEE_ALL))


@tagged('post_install', '-at_install')
class TestSeeAllUserFormTour(HttpCase):

    def test_grant_see_all_from_user_form(self):
        user = new_test_user(self.env, 'rti_form_tour', name='RTI Form Tour User',
                             groups='sales_team.group_sale_salesman')
        self.assertFalse(user.has_group(SEE_ALL))
        self.start_tour(f'/odoo/action-base.action_res_users/{user.id}',
                        'sale_ready_to_invoice_user_form_tour', login='admin')
        self.assertTrue(user.has_group(SEE_ALL))
        self.assertTrue(user.has_group('sales_team.group_sale_salesman'))
